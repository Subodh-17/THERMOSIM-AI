"""IR-LOW-01: the local artifact store never follows a link in the last path component (torch-free; runs in CI)."""

from __future__ import annotations

import os
from pathlib import Path
import threading

import pytest

from thermosim.backend.artifacts import LocalDirectoryArtifactStore
from thermosim.backend.core import BackendError


def _dir_link(target: Path, link: Path) -> None:
    if os.name == "nt":  # junctions need no privilege on Windows
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def _file_link(target: Path, link: Path) -> None:
    try:
        os.symlink(target, link)
    except OSError:
        if os.name == "nt":
            pytest.skip("File symlinks need Windows Developer Mode or admin here; the Linux CI job runs this case.")
        raise


@pytest.fixture()
def store_and_outside(tmp_path: Path) -> tuple[LocalDirectoryArtifactStore, Path]:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.npz").write_bytes(b"not yours")
    store = LocalDirectoryArtifactStore(tmp_path / "root")
    (store.root_dir / "results").mkdir()
    return store, outside


def _assert_rejected(store: LocalDirectoryArtifactStore, key: str) -> None:
    for op in (store.head_object_length, store.read_object_bounded, store.delete_object):
        with pytest.raises(BackendError) as ei:
            op(key)
        assert (ei.value.status_code, ei.value.code) == (400, "invalid_object_key")
    with pytest.raises(BackendError):
        store.write_direct(key, b"x")


def test_normal_file_round_trip(store_and_outside) -> None:  # type: ignore[no-untyped-def]
    store, _outside = store_and_outside
    store.write_direct("results/a/attempt_1.npz", b"payload")
    assert store.head_object_length("results/a/attempt_1.npz") == 7
    assert store.read_object_bounded("results/a/attempt_1.npz") == b"payload"
    store.delete_object("results/a/attempt_1.npz")
    store.delete_object("results/a/attempt_1.npz")  # idempotent


def test_missing_target_is_not_found_not_rejected(store_and_outside) -> None:  # type: ignore[no-untyped-def]
    store, _outside = store_and_outside
    with pytest.raises(BackendError) as ei:
        store.head_object_length("results/none.npz")
    assert ei.value.code == "artifact_not_found"
    store.delete_object("results/none.npz")


def test_symlink_to_file_outside_root_is_rejected(store_and_outside) -> None:  # type: ignore[no-untyped-def]
    store, outside = store_and_outside
    _file_link(outside / "secret.npz", store.root_dir / "results" / "leak.npz")
    _assert_rejected(store, "results/leak.npz")
    assert (outside / "secret.npz").read_bytes() == b"not yours"


def test_link_to_directory_is_rejected_as_last_component_and_as_parent(store_and_outside) -> None:  # type: ignore[no-untyped-def]
    store, outside = store_and_outside
    _dir_link(outside, store.root_dir / "results" / "dirlink")
    _assert_rejected(store, "results/dirlink")
    _assert_rejected(store, "results/dirlink/secret.npz")
    assert (outside / "secret.npz").read_bytes() == b"not yours"


def test_dangling_link_is_rejected(store_and_outside) -> None:  # type: ignore[no-untyped-def]
    store, outside = store_and_outside
    gone = outside / "gone"
    gone.mkdir()
    _dir_link(gone, store.root_dir / "results" / "dangling")
    gone.rmdir()
    with pytest.raises(BackendError) as ei:
        store.delete_object("results/dangling")
    assert ei.value.code == "invalid_object_key"


def test_concurrent_write_read_delete_never_misreports_an_escape(store_and_outside) -> None:  # type: ignore[no-untyped-def]
    """Windows delete-pending files must not look like links or escapes (the L3 race)."""
    store, _outside = store_and_outside
    key = "results/race/attempt_1.npz"
    bad: list[str] = []
    stop = threading.Event()

    def _churn() -> None:
        while not stop.is_set():
            try:
                store.write_direct(key, b"z" * 4096)
                store.delete_object(key)
            except BackendError as exc:
                if exc.code == "invalid_object_key":
                    bad.append(exc.code)
            except OSError:
                pass  # Windows sharing violations between writers are expected noise here

    def _probe() -> None:
        for _ in range(400):
            for op in (store.head_object_length, store.delete_object):
                try:
                    op(key)
                except BackendError as exc:
                    if exc.code == "invalid_object_key":
                        bad.append(exc.code)
                except OSError:
                    pass

    threads = [threading.Thread(target=_churn) for _ in range(2)] + [threading.Thread(target=_probe) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads[2:]:
        t.join()
    stop.set()
    for t in threads[:2]:
        t.join()
    assert bad == []
