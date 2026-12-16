"""Package 6 tests for TSIM v1 binary field transport (`G-17`)."""

from __future__ import annotations

from pathlib import Path
import struct

from fastapi.testclient import TestClient
import numpy as np
import pytest

from thermosim.backend.app import create_app
from thermosim.backend.binary_protocol import (
    TSIM_MAGIC,
    decode_binary_envelope,
    encode_binary_envelope,
)
from thermosim.backend.core import BackendSettings


def test_tsim_protocol_roundtrip_alignment_and_adversarial_guards() -> None:
    rng = np.random.default_rng(7)
    # Odd element count (51 * 51 * 51 = 132,651): float32 byte_length = 530,604 (not divisible by 8)
    arr_a = (300.0 + 50.0 * rng.random((51, 51, 51))).astype(np.float64)
    arr_b = np.abs(arr_a - 310.0)

    blob_f32 = encode_binary_envelope(
        kind=2,
        dtype="float32",
        metadata_dict={"case_id": "Case-2B"},
        arrays=[("a", arr_a), ("b", arr_b)],
    )
    kind, dtype, meta, arrays = decode_binary_envelope(blob_f32)
    assert kind == 2
    assert dtype == "float32"
    assert [d["byte_offset"] % 8 for d in meta["arrays"]] == [0, 0]
    np.testing.assert_allclose(arrays["a"], arr_a.astype(np.float32), rtol=0, atol=0)
    np.testing.assert_allclose(arrays["b"], arr_b.astype(np.float32), rtol=0, atol=0)

    # Adversarial cases
    with pytest.raises(ValueError, match="NaN or Inf"):
        encode_binary_envelope(
            kind=1,
            dtype="float64",
            metadata_dict={},
            arrays=[("bad", np.array([[np.nan, 1.0]]))],
        )

    with pytest.raises(ValueError, match="Truncated"):
        decode_binary_envelope(blob_f32[:8])

    with pytest.raises(ValueError, match="Truncated"):
        decode_binary_envelope(blob_f32[:-16])

    bad_magic = b"NOPE" + blob_f32[4:]
    with pytest.raises(ValueError, match="magic"):
        decode_binary_envelope(bad_magic)

    bad_ver = blob_f32[:4] + struct.pack("<B", 99) + blob_f32[5:]
    with pytest.raises(ValueError, match="version"):
        decode_binary_envelope(bad_ver)


def test_results_and_compare_binary_parity_size_bounds_and_errors(tmp_path: Path) -> None:
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs_bin"))
    with TestClient(app) as client:
        # 1) 1D Case-1A exact parity
        r1 = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 101,
                "nt": 51,
                "wait_for_completion": True,
            },
        )
        assert r1.status_code == 202
        sid_1d = r1.json()["simulation_id"]

        res_json = client.get(f"/api/simulations/{sid_1d}/results").json()
        r1_bin64 = client.get(
            f"/api/simulations/{sid_1d}/results",
            params={"encoding": "binary", "dtype": "float64"},
        )
        assert r1_bin64.status_code == 200
        assert r1_bin64.headers["content-type"] == "application/octet-stream"
        k64, dt64, meta64, arrs64 = decode_binary_envelope(r1_bin64.content)
        assert k64 == 1 and dt64 == "float64"
        assert meta64["coordinates"] == res_json["coordinates"]
        assert meta64["energy_metrics"] == res_json["energy_metrics"]
        np.testing.assert_array_equal(arrs64["temperature_field"], np.asarray(res_json["temperature_field"]["data"]))

        # 2) 2D Case-2A (51x51x101 = 262,701 pts): full-res allowed via binary, JSON keeps 250k cap
        r2 = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-2A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 51,
                "ny": 51,
                "nt": 101,
                "wait_for_completion": True,
            },
        )
        assert r2.status_code == 202
        sid_2d = r2.json()["simulation_id"]

        # Un-downsampled > 250k rejected in JSON, succeeds in binary
        assert client.get(f"/api/simulations/{sid_2d}/results", params={"auto_downsample": False}).status_code == 422
        full_bin = client.get(
            f"/api/simulations/{sid_2d}/results",
            params={"auto_downsample": False, "encoding": "binary", "dtype": "float64"},
        )
        assert full_bin.status_code == 200
        _kf, _df, meta_full, arrs_full = decode_binary_envelope(full_bin.content)
        assert arrs_full["temperature_field"].shape == (101, 51, 51)
        assert meta_full["temperature_field"]["downsampled"] is False

        # Auto-downsampled payload size reduction check: JSON vs binary float32
        ds_json_resp = client.get(f"/api/simulations/{sid_2d}/results", params={"auto_downsample": True})
        ds_bin32_resp = client.get(
            f"/api/simulations/{sid_2d}/results",
            params={"auto_downsample": True, "encoding": "binary", "dtype": "float32"},
        )
        assert ds_json_resp.status_code == 200 and ds_bin32_resp.status_code == 200
        assert len(ds_bin32_resp.content) < len(ds_json_resp.content) * 0.35

        _k32, _d32, _m32, arrs32 = decode_binary_envelope(ds_bin32_resp.content)
        ds_json_arr = np.asarray(ds_json_resp.json()["temperature_field"]["data"], dtype=np.float64)
        np.testing.assert_allclose(arrs32["temperature_field"], ds_json_arr, rtol=1e-6, atol=1e-4)

        # Compare binary parity + size reduction
        cmp_json_resp = client.post(
            f"/api/simulations/{sid_2d}/compare",
            json={"reference_solver": "analytical", "include_fields": True, "auto_downsample": True},
        )
        cmp_bin32_resp = client.post(
            f"/api/simulations/{sid_2d}/compare",
            params={"encoding": "binary", "dtype": "float32"},
            json={"reference_solver": "analytical", "include_fields": True, "auto_downsample": True},
        )
        assert cmp_json_resp.status_code == 200 and cmp_bin32_resp.status_code == 200
        assert len(cmp_bin32_resp.content) < len(cmp_json_resp.content) * 0.30

        ck, cd, cmeta, carrs = decode_binary_envelope(cmp_bin32_resp.content)
        assert ck == 2 and cd == "float32"
        cmp_json_body = cmp_json_resp.json()
        assert cmeta["metrics"] == cmp_json_body["metrics"]
        np.testing.assert_allclose(
            carrs["reference_temperature_field"],
            np.asarray(cmp_json_body["reference_temperature_field"]),
            rtol=1e-6,
            atol=1e-4,
        )
        np.testing.assert_allclose(
            carrs["abs_error_field"],
            np.asarray(cmp_json_body["abs_error_field"]),
            rtol=1e-6,
            atol=1e-4,
        )

        # Unknown ID still returns structured 404 JSON even when encoding=binary
        err_404 = client.get("/api/simulations/missing123/results", params={"encoding": "binary"})
        assert err_404.status_code == 404
        assert err_404.json()["error"]["code"] == "simulation_not_found"

        # Invalid encoding -> 422
        assert client.get(f"/api/simulations/{sid_1d}/results", params={"encoding": "xml"}).status_code == 422


def test_tsim_protocol_rejects_negative_lengths_bad_shapes_and_dtype_mismatch() -> None:
    import json as _json

    from thermosim.backend.binary_protocol import HEADER_STRUCT

    def _raw_with_meta(meta: dict, dtype_code: int = 1) -> bytes:
        mb = _json.dumps(meta).encode("utf-8")
        return HEADER_STRUCT.pack(TSIM_MAGIC, 1, 1, dtype_code, len(mb)) + mb + b"\x00" * 16

    with pytest.raises(ValueError, match="Invalid tensor shape"):
        decode_binary_envelope(
            _raw_with_meta({"arrays": [{"name": "x", "dtype": "float32", "shape": [-1, 1], "byte_offset": 256, "byte_length": -4}]})
        )

    with pytest.raises(ValueError, match="disagrees with header dtype"):
        decode_binary_envelope(
            _raw_with_meta({"arrays": [{"name": "x", "dtype": "float64", "shape": [2, 2], "byte_offset": 256, "byte_length": 32}]})
        )
