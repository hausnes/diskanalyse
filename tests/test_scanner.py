import os
import sys
import threading

import pytest

from diskanalyse.core import Category, ScanCancelled, scan, scanner

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="Gjeld macOS og Linux")


def write(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(os.urandom(size))
    return path


@pytest.fixture
def tree(tmp_path):
    write(tmp_path / "film.mp4", 300_000)
    write(tmp_path / "musikk" / "a.mp3", 100_000)
    write(tmp_path / "musikk" / "album" / "b.MP3", 50_000)
    write(tmp_path / "tom" / "ingenting", 0)
    return tmp_path


def test_totals_include_subdirectories(tree):
    root = scan(tree).root
    assert (root.file_count, root.size) == (4, 450_000)
    music = next(c for c in root.children if c.name == "musikk")
    assert (music.file_count, music.size) == (2, 150_000)
    assert music.path == os.path.join(os.path.realpath(tree), "musikk")


def test_extensions_and_categories(tree):
    result = scan(tree)
    assert result.extensions[".mp3"].count == 2
    assert result.extensions[".mp3"].size == 150_000
    categories = result.categories()
    assert list(categories)[:2] == [Category.VIDEO, Category.AUDIO]
    assert sum(s.allocated for s in categories.values()) == result.root.allocated


def test_largest_files_and_dirs(tree):
    result = scan(tree, top_count=2)
    assert [f.name for f in result.largest_files()] == ["film.mp4", "a.mp3"]
    assert os.path.isfile(result.largest_files()[0].path)
    assert [d.name for d in result.largest_dirs(2)] == ["musikk", "album"]


def test_files_over_threshold(tree):
    result = scan(tree, record_min_size=60_000)
    assert [f.name for f in result.files_over(60_000)] == ["film.mp4", "a.mp3"]
    assert [f.name for f in result.files_over(200_000)] == ["film.mp4"]
    with pytest.raises(ValueError):
        result.files_over(1)


def test_missing_folder_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        scan(tmp_path / "finst-ikkje")


def test_cancel(tree):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(ScanCancelled):
        scan(tree, cancel=cancel)


def test_final_progress_matches_result(tree):
    reports = []
    result = scan(tree, on_progress=reports.append)
    assert reports[-1].files == result.root.file_count
    assert reports[-1].allocated == result.root.allocated


@posix_only
def test_symlinks_are_not_followed(tree):
    (tree / "loop").symlink_to(tree)
    (tree / "film-lenkje.mp4").symlink_to(tree / "film.mp4")
    assert scan(tree).root.file_count == 4


@posix_only
def test_hard_links_are_counted_once(tree):
    os.link(tree / "film.mp4", tree / "kopi.mp4")
    assert scan(tree).root.size == 450_000


@posix_only
def test_sparse_file_uses_allocated_size(tmp_path):
    with open(tmp_path / "sparse.bin", "wb") as f:
        f.write(b"x")
        f.truncate(50_000_000)
    root = scan(tmp_path).root
    assert root.size == 50_000_000
    assert root.allocated < root.size


@posix_only
@pytest.mark.skipif(getattr(os, "geteuid", lambda: 1)() == 0, reason="root kan lese alt")
def test_unreadable_folder_is_reported(tree):
    locked = tree / "musikk" / "album"
    locked.chmod(0)
    try:
        result = scan(tree)
    finally:
        locked.chmod(0o700)
    assert [e.path for e in result.errors] == [os.path.realpath(locked)]
    assert result.root.file_count == 3


@posix_only
def test_other_disks_are_skipped(tree, monkeypatch):
    monkeypatch.setattr(scanner, "allowed_devices", lambda root: set())
    result = scan(tree)
    assert result.root.file_count == 1
    assert len(result.skipped_mounts) == 2


@pytest.mark.skipif(sys.platform != "darwin", reason="Gjeld macOS")
def test_cloud_only_folders_are_skipped(tree, monkeypatch):
    monkeypatch.setattr(scanner, "is_cloud_only", lambda st: True)
    result = scan(tree)
    assert len(result.skipped_cloud_dirs) == 2
    assert result.largest_files()[0].is_cloud_only
