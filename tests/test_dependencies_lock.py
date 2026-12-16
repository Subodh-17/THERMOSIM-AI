"""Reproducible dependency lockfile and pyproject.toml consistency tests (G-07)."""

from __future__ import annotations

import ast
import importlib.metadata as meta
from pathlib import Path
import re
import sys
import tomllib

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
LOCK_PATH = REPO_ROOT / "requirements.lock.txt"
CUDA_INDEX_URL = "https://download.pytorch.org/whl/cu130"


def _parse_lockfile(path: Path) -> tuple[list[str], dict[str, str], bool]:
    extra_indexes: list[str] = []
    pins: dict[str, str] = {}
    has_editable = False

    for lineno, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("--extra-index-url"):
            parts = line.split(None, 1)
            assert len(parts) == 2 and parts[1].strip(), f"Malformed --extra-index-url at line {lineno}"
            extra_indexes.append(parts[1].strip())
            continue
        if line in {"-e .", "-e .\\"}:
            has_editable = True
            continue
        req = Requirement(line)
        specs = list(req.specifier)
        assert len(specs) == 1 and specs[0].operator == "==", (
            f"Lockfile entry must use exact == pin at line {lineno}: {line!r}"
        )
        key = canonicalize_name(req.name)
        if req.marker and not req.marker.evaluate():
            continue
        assert key not in pins, f"Duplicate active package in requirements.lock.txt: {key}"
        pins[key] = specs[0].version

    return extra_indexes, pins, has_editable


def test_pyproject_dependency_groups_cleanly_separated() -> None:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    project = data["project"]
    runtime_reqs = {canonicalize_name(Requirement(r).name): Requirement(r) for r in project["dependencies"]}
    opt = project["optional-dependencies"]

    dev_reqs = {canonicalize_name(Requirement(r).name): Requirement(r) for r in opt["dev"]}
    backend_reqs = {canonicalize_name(Requirement(r).name): Requirement(r) for r in opt["backend"]}
    cloud_reqs = {canonicalize_name(Requirement(r).name): Requirement(r) for r in opt["cloud"]}
    e2e_reqs = {canonicalize_name(Requirement(r).name): Requirement(r) for r in opt["e2e"]}

    # Runtime core stays clean (no test/web/E2E leakage) and avoids hardcoding +cu130 local tag
    assert {"numpy", "scipy", "torch", "matplotlib", "pydantic", "psutil"} <= set(runtime_reqs)
    assert "fastapi" not in runtime_reqs
    assert "pytest" not in runtime_reqs
    assert "hypothesis" not in runtime_reqs
    assert "playwright" not in runtime_reqs
    assert "+cu" not in str(runtime_reqs["torch"].specifier)

    # Extras declare Hypothesis in dev, FastAPI/Uvicorn/httpx in backend, Postgres/JWT/Ed25519 in cloud, Playwright in e2e
    assert {"pytest", "hypothesis"} <= set(dev_reqs)
    assert {"fastapi", "uvicorn", "httpx"} <= set(backend_reqs)
    assert {"psycopg", "psycopg-binary", "pyjwt", "cryptography"} <= set(cloud_reqs)
    assert {"playwright"} <= set(e2e_reqs)
    groups = (runtime_reqs, dev_reqs, backend_reqs, cloud_reqs, e2e_reqs)
    for i, gi in enumerate(groups):
        for gj in groups[i + 1 :]:
            assert set(gi).isdisjoint(gj)
    assert any("thermosim[dev,backend,cloud,e2e]" in item for item in opt["all"])


def test_lockfile_pins_all_direct_transitive_and_env_versions() -> None:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    project = data["project"]
    all_direct_strs = list(project["dependencies"])
    for group in ("dev", "backend", "cloud", "e2e"):
        all_direct_strs.extend(project["optional-dependencies"][group])
    direct_reqs = {canonicalize_name(Requirement(r).name): Requirement(r) for r in all_direct_strs}

    extra_indexes, pins, has_editable = _parse_lockfile(LOCK_PATH)
    assert CUDA_INDEX_URL in extra_indexes
    assert has_editable is True

    # Every declared direct dependency + starlette must be locked and satisfy pyproject range
    expected_present = set(direct_reqs) | {"starlette"}
    missing = expected_present - set(pins)
    assert not missing, f"Direct/key backend packages missing from requirements.lock.txt: {sorted(missing)}"

    for pkg, req in direct_reqs.items():
        ver = Version(pins[pkg])
        assert req.specifier.contains(ver, prereleases=True), (
            f"Locked {pkg}=={ver} does not satisfy pyproject constraint {req}"
        )

    # Every locked package must match the active runtime .venv distribution version (first in sys.path order)
    installed: dict[str, meta.Distribution] = {}
    for d in meta.distributions():
        installed.setdefault(canonicalize_name(d.metadata["Name"]), d)
    for pkg, locked_ver in pins.items():
        assert pkg in installed, f"Locked package {pkg} is missing from active .venv"
        assert installed[pkg].version == locked_ver, (
            f"Version drift for {pkg}: lock={locked_ver}, .venv={installed[pkg].version}"
        )

    # Transitive non-optional closure of all direct packages must be completely covered in lockfile
    visited: set[str] = set()
    queue = list(direct_reqs.keys())
    env_ctx = {"extra": ""}
    while queue:
        pkg = queue.pop(0)
        if pkg in visited:
            continue
        visited.add(pkg)
        assert pkg in pins, f"Transitive runtime dependency {pkg!r} omitted from requirements.lock.txt"
        dist = installed[pkg]
        for req_str in dist.requires or []:
            req = Requirement(req_str)
            if req.marker and not req.marker.evaluate(env_ctx):
                continue
            dep_key = canonicalize_name(req.name)
            assert dep_key in pins, f"Required transitive dep {dep_key!r} (from {pkg}) missing from lockfile"
            assert req.specifier.contains(Version(pins[dep_key]), prereleases=True), (
                f"Locked {dep_key}=={pins[dep_key]} violates {pkg}'s requirement {req}"
            )
            if dep_key not in visited:
                queue.append(dep_key)


def test_repo_third_party_imports_are_declared_and_locked() -> None:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    declared = {
        canonicalize_name(Requirement(r).name)
        for r in (
            data["project"]["dependencies"]
            + data["project"]["optional-dependencies"]["dev"]
            + data["project"]["optional-dependencies"]["backend"]
            + data["project"]["optional-dependencies"]["cloud"]
            + data["project"]["optional-dependencies"]["e2e"]
        )
    }
    _, pins, _ = _parse_lockfile(LOCK_PATH)

    import_to_dist = {
        "cryptography": "cryptography",
        "fastapi": "fastapi",
        "httpx": "httpx",
        "hypothesis": "hypothesis",
        "jwt": "pyjwt",
        "matplotlib": "matplotlib",
        "numpy": "numpy",
        "packaging": "packaging",
        "playwright": "playwright",
        "psutil": "psutil",
        "psycopg": "psycopg",
        "pydantic": "pydantic",
        "pytest": "pytest",
        "scipy": "scipy",
        "starlette": "starlette",
        "torch": "torch",
        "uvicorn": "uvicorn",
    }
    local_roots = {"thermosim", "tests", "_e2e_support", "experiments"}
    discovered: set[str] = set()
    importorskip_re = re.compile(r'importorskip\(\s*["\']([A-Za-z0-9_.-]+)["\']')

    for folder in ("src", "tests"):
        for py_path in (REPO_ROOT / folder).rglob("*.py"):
            src = py_path.read_text(encoding="utf-8")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        discovered.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    discovered.add(node.module.split(".")[0])
            for m in importorskip_re.finditer(src):
                discovered.add(m.group(1).split(".")[0])

    third_party = sorted(i for i in discovered if i not in sys.stdlib_module_names and i not in local_roots)
    for mod in third_party:
        assert mod in import_to_dist, f"Unmapped third-party import {mod!r} found in src/tests"
        dist_key = import_to_dist[mod]
        assert dist_key in declared or dist_key in pins, f"{dist_key} missing from pyproject/lock"
        assert dist_key in pins, f"{dist_key} missing from requirements.lock.txt"
