"""Export the recorded result behind the home page's "View sample result" button.

Reads committed evidence (never re-runs anything) and writes ``frontend/public/samples/case-1b.json``,
plus the start page pictures ``plate-<seconds>s.webp`` from the recorded Case-2B prediction.
``tests/test_sample_fields_export.py`` fails if the published copy drifts from that evidence.

Case-1B is used because its recorded accuracy is the best of the canonical cases in physical units
(relative L2 0.029%, largest error 0.095 K, energy imbalance 0.002%), measured against an exact
closed-form solution, with no case-specific allowance.

Usage: python scripts/export_sample_fields.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CASE_DIR = ROOT / "experiments" / "pinn" / "outputs" / "Case-1B"
OUT = ROOT / "frontend" / "public" / "samples" / "case-1b.json"
T_STRIDE = 2
X_STRIDE = 2
DECIMALS = 3
PLATE_FIELDS = CASE_DIR.parent / "Case-2B" / "fields.npz"
PLATE_SECONDS = (0, 100, 400)


def build() -> dict:
    fields_path = CASE_DIR / "fields.npz"
    metrics = json.loads((CASE_DIR / "metrics.json").read_text(encoding="utf-8"))
    evaluation = json.loads((CASE_DIR / "eval_manifest.json").read_text(encoding="utf-8"))
    case = evaluation["case"]
    with np.load(fields_path, allow_pickle=False) as z:
        pinn, ref, x, t = z["T_pinn"], z["T_ref"], z["x"], z["t"]
        checkpoint = json.loads(str(z["metadata_json"]))["checkpoint_sha256"]
    if checkpoint != evaluation["checkpoint_sha256"]:
        raise ValueError("fields.npz and eval_manifest.json come from different checkpoints")
    if not np.isclose(np.abs(pinn - ref).max(), metrics["l_inf"], rtol=1e-6):
        raise ValueError("metrics.json does not describe the field in fields.npz")

    def thin(field: np.ndarray) -> list:
        return np.round(field[::T_STRIDE, ::X_STRIDE], DECIMALS).tolist()

    return {
        "title": "Insulated steel rod, hot at one end",
        "description": (
            f"A {case['geometry']['Lx']} m carbon steel rod starts at {case['initial_temperature']['max']:.0f} K at one end and "
            f"{case['initial_temperature']['min']:.0f} K at the other. Both ends are insulated, so no heat leaves: "
            f"over {case['t_max']:.0f} seconds it spreads from the hot end towards the cold end."
        ),
        "case_id": case["case_id"],
        "recorded_utc": evaluation["evaluated_utc"],
        "source": {
            "path": fields_path.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(fields_path.read_bytes()).hexdigest(),
            "checkpoint_sha256": checkpoint,
        },
        "downsampling": {
            "original_shape_t_x": list(pinn.shape),
            "t_stride": T_STRIDE,
            "x_stride": X_STRIDE,
            "decimals": DECIMALS,
        },
        "accuracy_full_resolution": {
            "reference": metrics["reference_source"],
            "relative_l2_delta_t": metrics["relative_l2_delta_t"],
            "l_inf_K": metrics["l_inf"],
        },
        "x_m": np.round(x[::X_STRIDE], 6).tolist(),
        "t_s": np.round(t[::T_STRIDE], 6).tolist(),
        "T_pinn_K": thin(pinn),
        "T_ref_K": thin(ref),
    }


def render(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def write_plates() -> None:
    """Network prediction on the plate, Inferno colours, one fixed 300-400 K scale for every picture."""
    from matplotlib import colormaps
    from PIL import Image

    with np.load(PLATE_FIELDS, allow_pickle=False) as z:
        pinn, t = z["T_pinn"], z["t"]
    for seconds in PLATE_SECONDS:
        field = pinn[int(np.argmin(np.abs(t - seconds)))].T[::-1]  # rows = y, top edge first
        rgb = colormaps["inferno"](np.clip((field - 300) / 100, 0, 1), bytes=True)[..., :3]
        Image.fromarray(rgb).resize((400, 300), Image.Resampling.BICUBIC).save(OUT.with_name(f"plate-{seconds}s.webp"), quality=85)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(build()), encoding="utf-8", newline="\n")
    write_plates()
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size} bytes)")
