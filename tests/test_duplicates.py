import os
import subprocess
import sys
import threading

import pytest

from diskanalyse.core import ScanCancelled, duplicates, find_duplicates, scan

SIZE = 300_000


def search(path, **kwargs):
    return find_duplicates(scan(path, record_min_size=1).recorded_files, **kwargs)


def groups(result):
    return [[f.name for f in group.files] for group in result.groups]


def test_finds_identical_files(tmp_path):
    data = os.urandom(SIZE)
    (tmp_path / "mappe").mkdir()
    for name in ("a", "b", "mappe/c"):
        (tmp_path / name).write_bytes(data)
    (tmp_path / "unik").write_bytes(os.urandom(SIZE))
    result = search(tmp_path)
    assert groups(result) == [["a", "b", "c"]]
    assert result.groups[0].size == SIZE
    assert result.reclaimable == 2 * result.groups[0].files[0].allocated


def test_difference_in_the_middle_is_found(tmp_path):
    data = bytearray(os.urandom(SIZE))
    (tmp_path / "a").write_bytes(data)
    data[SIZE // 2] ^= 1  # Utanfor prøvene i steg 1.
    (tmp_path / "b").write_bytes(data)
    assert groups(search(tmp_path)) == []


def test_groups_are_sorted_by_reclaimable_and_filtered_by_size(tmp_path):
    for name, size in (("liten", 10_000), ("stor", SIZE)):
        data = os.urandom(size)
        (tmp_path / f"{name}1").write_bytes(data)
        (tmp_path / f"{name}2").write_bytes(data)
    assert groups(search(tmp_path)) == [["stor1", "stor2"], ["liten1", "liten2"]]
    assert groups(search(tmp_path, min_size=SIZE)) == [["stor1", "stor2"]]


def test_empty_files_are_ignored(tmp_path):
    (tmp_path / "a").touch()
    (tmp_path / "b").touch()
    assert groups(find_duplicates(scan(tmp_path).top_files)) == []


def test_changed_and_deleted_files_are_reported(tmp_path):
    data = os.urandom(SIZE)
    for name in "abcd":
        (tmp_path / name).write_bytes(data)
    files = scan(tmp_path, record_min_size=1).recorded_files
    (tmp_path / "a").write_bytes(b"ny")
    (tmp_path / "b").unlink()
    result = find_duplicates(files)
    assert groups(result) == [["c", "d"]]
    assert sorted(os.path.basename(e.path) for e in result.errors) == ["a", "b"]


def test_cloud_files_are_never_opened(tmp_path, monkeypatch):
    data = os.urandom(SIZE)
    (tmp_path / "a").write_bytes(data)
    (tmp_path / "b").write_bytes(data)
    files = scan(tmp_path, record_min_size=1).recorded_files
    monkeypatch.setattr(duplicates, "is_cloud_only", lambda st: True)
    monkeypatch.setattr("builtins.open", lambda *a, **k: pytest.fail("Opna ei skyfil"))
    result = find_duplicates(files)
    assert (result.groups, result.skipped_cloud) == ([], 2)


def test_cancel_and_progress(tmp_path):
    data = os.urandom(SIZE)
    (tmp_path / "a").write_bytes(data)
    (tmp_path / "b").write_bytes(data)
    reports = []
    search(tmp_path, on_progress=reports.append)
    assert reports[-1].is_full_read
    assert reports[-1].done == reports[-1].total == 2 * SIZE

    cancel = threading.Event()
    cancel.set()
    with pytest.raises(ScanCancelled):
        search(tmp_path, cancel=cancel)


@pytest.mark.skipif(sys.platform != "darwin", reason="Gjeld macOS")
def test_apfs_clones_have_nothing_to_reclaim(tmp_path):
    (tmp_path / "a").write_bytes(os.urandom(SIZE))
    clone = subprocess.run(["cp", "-c", tmp_path / "a", tmp_path / "b"], capture_output=True)
    if clone.returncode:
        pytest.skip("Filsystemet støttar ikkje klonar")
    result = search(tmp_path)
    assert groups(result) == [["a", "b"]]
    assert result.reclaimable == 0
