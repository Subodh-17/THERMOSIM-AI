"""Canonical heat-transfer case catalog, checkpoint inspection, and evidence verification."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import threading
from typing import Any

from thermosim.physics import ProblemSpec, get_canonical_case, list_canonical_cases
from .core import CANONICAL_VALIDATED_RESOLUTIONS
from .schemas import CaseDetailResponse, CaseSummaryResponse, ValidationAssessment
from .validation import CANONICAL_THRESHOLDS, build_validation_assessment


@dataclass(frozen=True)
class _InspectedCase:
    has_ckpt: bool
    model_type: str | None
    checkpoint_sha256: str | None
    pinn_config: dict[str, Any] | None
    is_ref_only: bool
    modes: list[str]
    val_res: dict[str, int | None] | None
    metrics: dict[str, Any] | None
    assess: ValidationAssessment
    sci_ok: bool


class CanonicalCaseCatalog:
    """Thread-safe registry for canonical cases, checkpoint digests, and evidence caching."""

    def __init__(self, outputs_dir: Path, *, require_weights_on_disk: bool = True) -> None:
        self.outputs_dir = Path(outputs_dir)
        self.require_weights_on_disk = bool(require_weights_on_disk)
        self._evidence_lock = threading.Lock()
        # Content-addressed cache keyed on ((len, sha256) of metrics, (len, sha256) of eval_manifest)
        self._canonical_metrics_cache: dict[
            str,
            tuple[tuple[tuple[int, str], tuple[int, str] | None], dict[str, Any] | None, str | None, str | None],
        ] = {}

    def read_canonical_evidence(
        self,
        case_id: str,
        expected_ckpt_sha: str | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Load canonical metrics.json and verify eval_manifest.json + model.pt SHA-256 identity."""
        cdir = self.outputs_dir / case_id
        mpath = cdir / "metrics.json"
        epath = cdir / "eval_manifest.json"
        ptpath = cdir / "model.pt"

        if not mpath.is_file():
            with self._evidence_lock:
                self._canonical_metrics_cache.pop(case_id, None)
            return None, "metrics_missing"

        try:
            m_bytes = mpath.read_bytes()
        except OSError:
            with self._evidence_lock:
                self._canonical_metrics_cache.pop(case_id, None)
            return None, "corrupt_json"
        m_digest = (len(m_bytes), hashlib.sha256(m_bytes).hexdigest())

        e_bytes: bytes | None = None
        e_digest: tuple[int, str] | None = None
        if epath.is_file():
            try:
                e_bytes = epath.read_bytes()
                e_digest = (len(e_bytes), hashlib.sha256(e_bytes).hexdigest())
            except OSError:
                e_bytes = None
                e_digest = (-1, "")

        actual_sha: str | None = None
        if expected_ckpt_sha is None and ptpath.is_file():
            try:
                actual_sha = hashlib.sha256(ptpath.read_bytes()).hexdigest()
            except OSError:
                actual_sha = None

        content_key = (m_digest, e_digest)
        with self._evidence_lock:
            cached = self._canonical_metrics_cache.get(case_id)
            if cached is not None and cached[0] == content_key:
                _ck, data, eval_sha, parse_err = cached
            else:
                parse_err = None
                data = None
                eval_sha = None
                try:
                    raw_m = json.loads(m_bytes.decode("utf-8"))
                    if not isinstance(raw_m, dict):
                        parse_err = "invalid_metrics_schema"
                    else:
                        data = raw_m
                except (UnicodeDecodeError, json.JSONDecodeError):
                    parse_err = "corrupt_json"

                if parse_err is None:
                    if not epath.is_file():
                        parse_err = "eval_manifest_missing"
                    elif e_bytes is None:
                        parse_err = "corrupt_json"
                    else:
                        try:
                            raw_e = json.loads(e_bytes.decode("utf-8"))
                            if not isinstance(raw_e, dict):
                                parse_err = "invalid_metrics_schema"
                            else:
                                sh = raw_e.get("checkpoint_sha256")
                                eval_sha = sh if isinstance(sh, str) else None
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            parse_err = "corrupt_json"

                self._canonical_metrics_cache[case_id] = (content_key, data, eval_sha, parse_err)

        if parse_err is not None:
            return data, parse_err

        ckpt_sha = expected_ckpt_sha or actual_sha
        if ckpt_sha is None:
            return data, "checkpoint_missing"
        if eval_sha is None or ckpt_sha != eval_sha:
            return data, "checkpoint_hash_mismatch"
        return data, None

    def read_canonical_metrics(self, case_id: str) -> dict[str, Any] | None:
        data, _err = self.read_canonical_evidence(case_id)
        return data

    def case_checkpoint_info(self, case_id: str) -> tuple[bool, str | None, str | None, dict[str, Any] | None]:
        cdir = self.outputs_dir / case_id
        man_p = cdir / "manifest.json"
        pt_p = cdir / "model.pt"
        eval_p = cdir / "eval_manifest.json"
        if not man_p.is_file():
            return False, None, None, None
        has_pt = pt_p.is_file()
        if self.require_weights_on_disk and not has_pt:
            return False, None, None, None
        if not has_pt and not eval_p.is_file():
            return False, None, None, None
        try:
            manifest = json.loads(man_p.read_text(encoding="utf-8"))
            if not isinstance(manifest, dict):
                return False, None, None, None
            pinn_cfg = manifest.get("pinn_config")
            if not isinstance(pinn_cfg, dict):
                pinn_cfg = {}
            mtype = str(pinn_cfg.get("model_type", "mlp"))
            if has_pt:
                sha = hashlib.sha256(pt_p.read_bytes()).hexdigest()
            else:
                ev_data = json.loads(eval_p.read_text(encoding="utf-8"))
                sha_raw = ev_data.get("checkpoint_sha256") if isinstance(ev_data, dict) else None
                sha = str(sha_raw) if isinstance(sha_raw, str) and sha_raw else None
                if sha is None:
                    return False, None, None, None
            return True, mtype, sha, pinn_cfg
        except (OSError, json.JSONDecodeError, ValueError):
            return False, None, None, None

    def _inspect_case(self, prob: ProblemSpec) -> _InspectedCase:
        cid = prob.case_id
        has_ckpt, mtype, sha, pinn_cfg = self.case_checkpoint_info(cid)
        gates = CANONICAL_THRESHOLDS.get(cid, {})
        is_ref_only = bool(gates.get("reference_only", False))
        modes = ["pinn_pretrained", "pinn_train", "reference"] if has_ckpt else ["pinn_train", "reference"]
        val_res = CANONICAL_VALIDATED_RESOLUTIONS.get(cid)
        if is_ref_only:
            metrics, ev_err = None, None
            assess_mode = "reference"
        elif not has_ckpt:
            metrics, ev_err = None, "checkpoint_missing"
            assess_mode = "pinn_pretrained"
        else:
            metrics, ev_err = self.read_canonical_evidence(cid, expected_ckpt_sha=sha)
            assess_mode = "pinn_pretrained"
        temp_u = "dimensionless" if prob.units.startswith("Dimensionless") else "K"
        assess, sci_ok = build_validation_assessment(
            case_id=cid,
            is_canonical=True,
            exec_mode=assess_mode,
            execution_status="not_started",
            nx=int(val_res["nx"]) if val_res and val_res["nx"] else 101,
            ny=int(val_res["ny"]) if val_res and val_res["ny"] else None,
            nt=int(val_res["nt"]) if val_res and val_res["nt"] else 101,
            temp_unit=temp_u,
            canonical_metrics=metrics,
            evidence_error=ev_err,
        )
        return _InspectedCase(
            has_ckpt=has_ckpt,
            model_type=mtype,
            checkpoint_sha256=sha,
            pinn_config=pinn_cfg,
            is_ref_only=is_ref_only,
            modes=modes,
            val_res=val_res,
            metrics=metrics,
            assess=assess,
            sci_ok=sci_ok,
        )

    def list_cases(self) -> list[CaseSummaryResponse]:
        summaries: list[CaseSummaryResponse] = []
        for cid in list_canonical_cases():
            prob = get_canonical_case(cid)
            info = self._inspect_case(prob)
            summaries.append(
                CaseSummaryResponse(
                    case_id=prob.case_id,
                    description=prob.description,
                    dimension=prob.dimension,
                    units=prob.units,
                    material_name=prob.material.name,
                    Lx=prob.Lx,
                    Ly=prob.Ly,
                    t_max=prob.t_max,
                    checkpoint_available=info.has_ckpt,
                    model_type=info.model_type,
                    supported_execution_modes=info.modes,
                    scientifically_validated=bool(info.has_ckpt and not info.is_ref_only and info.sci_ok),
                    validated_resolution=info.val_res,
                    validation_summary_status=info.assess.overall_status,
                )
            )
        return summaries

    def get_case(self, case_id: str) -> CaseDetailResponse:
        prob = get_canonical_case(case_id)
        info = self._inspect_case(prob)
        return CaseDetailResponse(
            case_id=prob.case_id,
            manifest=prob.case_manifest(),
            checkpoint_available=info.has_ckpt,
            model_type=info.model_type,
            checkpoint_sha256=info.checkpoint_sha256,
            pinn_config=info.pinn_config,
            canonical_metrics=info.metrics,
            supported_execution_modes=info.modes,
            scientifically_validated=bool(info.has_ckpt and not info.is_ref_only and info.sci_ok),
            validated_resolution=info.val_res,
            validation_assessment=info.assess,
        )
