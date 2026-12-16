"""Framed little-endian binary transport codec (`TSIM` v1) for dense simulation fields."""

from __future__ import annotations

import json
import struct
from typing import Any, Literal

import numpy as np

TSIM_MAGIC = b"TSIM"
TSIM_VERSION = 1
HEADER_STRUCT = struct.Struct("<4sBBBxI")  # magic(4), version(u8), kind(u8), dtype(u8), reserved(u8), json_len(u32)
DTypeName = Literal["float32", "float64"]

_DTYPE_TO_CODE: dict[str, int] = {"float32": 1, "float64": 2}
_CODE_TO_DTYPE: dict[int, DTypeName] = {1: "float32", 2: "float64"}
_DTYPE_TO_NUMPY: dict[str, np.dtype[Any]] = {
    "float32": np.dtype("<f4"),
    "float64": np.dtype("<f8"),
}


def _align8(n: int) -> int:
    return (n + 7) & ~7


def encode_binary_envelope(
    *,
    kind: Literal[1, 2],
    dtype: DTypeName,
    metadata_dict: dict[str, Any],
    arrays: list[tuple[str, np.ndarray]],
) -> bytes:
    """Serialize metadata + 8-byte-aligned contiguous little-endian numeric arrays into TSIM v1 bytes."""
    if dtype not in _DTYPE_TO_CODE:
        raise ValueError(f"Unsupported binary transport dtype {dtype!r}; expected 'float32' or 'float64'.")
    np_dtype = _DTYPE_TO_NUMPY[dtype]
    dtype_code = _DTYPE_TO_CODE[dtype]

    # Pre-materialize contiguous array byte chunks and compute exact byte offsets cleanly.
    encoded_arrays: list[tuple[str, list[int], bytes]] = []
    for name, arr in arrays:
        contiguous = np.ascontiguousarray(arr, dtype=np_dtype)
        if not np.all(np.isfinite(contiguous)):
            raise ValueError(f"Array '{name}' contains NaN or Inf values; refusing binary serialization.")
        encoded_arrays.append((name, list(contiguous.shape), contiguous.tobytes(order="C")))

    # Fixed-point offset calculation: header JSON includes exact byte_offset values.
    placeholder_descriptors = [
        {
            "name": name,
            "dtype": dtype,
            "shape": shape,
            "byte_offset": 0,
            "byte_length": len(raw),
        }
        for name, shape, raw in encoded_arrays
    ]
    envelope_meta = {
        **metadata_dict,
        "binary_protocol": {"magic": "TSIM", "version": TSIM_VERSION, "kind": kind, "dtype": dtype},
        "arrays": placeholder_descriptors,
    }
    # Converge decimal byte_offset digit widths + 8-byte alignment cleanly.
    meta_bytes = b""
    descriptors = placeholder_descriptors
    for _ in range(8):
        meta_bytes = json.dumps(
            {**envelope_meta, "arrays": descriptors},
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        cursor = _align8(HEADER_STRUCT.size + len(meta_bytes))
        next_descriptors = []
        for name, shape, raw in encoded_arrays:
            next_descriptors.append(
                {
                    "name": name,
                    "dtype": dtype,
                    "shape": shape,
                    "byte_offset": cursor,
                    "byte_length": len(raw),
                }
            )
            cursor = _align8(cursor + len(raw))
        if next_descriptors == descriptors:
            break
        descriptors = next_descriptors

    # Finalize metadata bytes matching the stabilized byte_offset table.
    meta_bytes = json.dumps(
        {**envelope_meta, "arrays": descriptors},
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    payload_start = _align8(HEADER_STRUCT.size + len(meta_bytes))
    if encoded_arrays and descriptors[0]["byte_offset"] != payload_start:
        raise RuntimeError("Binary envelope header offset calculation failed to converge.")

    total_bytes = descriptors[-1]["byte_offset"] + descriptors[-1]["byte_length"] if descriptors else payload_start
    out = bytearray(total_bytes)
    HEADER_STRUCT.pack_into(out, 0, TSIM_MAGIC, TSIM_VERSION, kind, dtype_code, len(meta_bytes))
    out[HEADER_STRUCT.size : HEADER_STRUCT.size + len(meta_bytes)] = meta_bytes

    for desc, (_name, _shape, raw) in zip(descriptors, encoded_arrays):
        off = int(desc["byte_offset"])
        out[off : off + len(raw)] = raw

    return bytes(out)


def decode_binary_envelope(payload: bytes) -> tuple[int, DTypeName, dict[str, Any], dict[str, np.ndarray]]:
    """Decode and validate a TSIM v1 binary envelope into (kind, dtype, metadata, arrays)."""
    if len(payload) < HEADER_STRUCT.size:
        raise ValueError(f"Truncated TSIM header: got {len(payload)} bytes.")
    magic, version, kind, dtype_code, json_len = HEADER_STRUCT.unpack_from(payload, 0)
    if magic != TSIM_MAGIC:
        raise ValueError(f"Invalid binary magic {magic!r}; expected {TSIM_MAGIC!r}.")
    if version != TSIM_VERSION:
        raise ValueError(f"Unsupported TSIM version {version}.")
    if dtype_code not in _CODE_TO_DTYPE:
        raise ValueError(f"Unknown TSIM dtype code {dtype_code}.")
    dtype = _CODE_TO_DTYPE[dtype_code]

    header_end = HEADER_STRUCT.size + json_len
    if json_len == 0 or header_end > len(payload):
        raise ValueError("Truncated TSIM JSON metadata block.")
    meta = json.loads(payload[HEADER_STRUCT.size : header_end].decode("utf-8"))
    if not isinstance(meta, dict):
        raise ValueError("TSIM metadata header must decode to a JSON object.")

    payload_start = _align8(header_end)
    np_dtype = _DTYPE_TO_NUMPY[dtype]
    itemsize = np_dtype.itemsize
    arrays_out: dict[str, np.ndarray] = {}
    for desc in meta.get("arrays", []):
        name = str(desc["name"])
        if desc.get("dtype") != dtype:
            raise ValueError(f"Array '{name}' dtype {desc.get('dtype')!r} disagrees with header dtype {dtype!r}.")
        shape = [int(d) for d in desc["shape"]]
        if not shape or any(d <= 0 for d in shape):
            raise ValueError(f"Invalid tensor shape {shape} for '{name}'.")
        offset = int(desc["byte_offset"])
        byte_length = int(desc["byte_length"])
        if byte_length < 0:
            raise ValueError(f"Negative byte_length={byte_length} for '{name}'.")
        if offset < payload_start or offset % 8 != 0:
            raise ValueError(f"Unaligned or out-of-bounds array offset {offset} for '{name}'.")
        if offset + byte_length > len(payload):
            raise ValueError(f"Truncated binary buffer for '{name}': needs {offset + byte_length}, got {len(payload)}.")
        expected_elems = int(np.prod(shape, dtype=np.int64))
        if byte_length != expected_elems * itemsize:
            raise ValueError(f"Array '{name}' byte_length={byte_length} mismatches shape={shape} * {itemsize}.")
        arr = np.frombuffer(payload, dtype=np_dtype, count=expected_elems, offset=offset).reshape(shape).copy()
        arrays_out[name] = arr

    return int(kind), dtype, meta, arrays_out
