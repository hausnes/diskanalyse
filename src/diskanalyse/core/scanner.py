"""Går gjennom ei mappe eller ein disk og samlar statistikk."""

import heapq
import os
import stat
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .categories import extension_of
from .models import DirNode, FileRecord, ScanError, ScanResult, Stats
from .platform_info import (
    IS_MACOS,
    IS_WINDOWS,
    MACOS_VOLUMES,
    allocated_size,
    allowed_devices,
    is_cloud_only,
)

DEFAULT_RECORD_MIN_SIZE = 1024 * 1024
DEFAULT_TOP_COUNT = 1000
_PROGRESS_INTERVAL = 0.1


@dataclass(slots=True, frozen=True)
class Progress:
    files: int
    allocated: int
    current_path: str


class ScanCancelled(Exception):
    """Brukaren avbraut skanninga."""


def scan(
    path: str | os.PathLike[str],
    *,
    on_progress: Callable[[Progress], None] | None = None,
    cancel: threading.Event | None = None,
    record_min_size: int = DEFAULT_RECORD_MIN_SIZE,
    top_count: int = DEFAULT_TOP_COUNT,
) -> ScanResult:
    """Skann `path` utan å endre noko.

    Mapper som ikkje kan lesast, stoppar ikkje skanninga, men hamnar i `errors`.
    Kastar OSError om sjølve `path` ikkje kan opnast, og ScanCancelled ved avbrot.
    `on_progress` blir kalla frå same tråd som skanninga.
    """
    root_path = os.path.realpath(path)
    with os.scandir(root_path):
        pass  # Gjev ein tydeleg feil med ein gong om mappa ikkje finst eller kan lesast.
    return _Scanner(root_path, on_progress, cancel, record_min_size, top_count).run()


class _Scanner:
    def __init__(self, root_path, on_progress, cancel, record_min_size, top_count):
        self.root_path = root_path
        self.on_progress = on_progress
        self.cancel = cancel
        self.record_min_size = record_min_size
        self.top_count = top_count

        self.devices = allowed_devices(root_path)
        self.extensions: dict[str, Stats] = {}
        self.recorded: list[FileRecord] = []
        # Teljaren i midten gjer at heapq aldri må samanlikne to FileRecord.
        self.top: list[tuple[int, int, FileRecord]] = []
        self.seen_links: set[tuple[int, int]] = set()
        self.errors: list[ScanError] = []
        self.skipped_mounts: list[str] = []
        self.skipped_cloud_dirs: list[str] = []
        self.files = 0
        self.allocated = 0
        self.next_report = 0.0

    def run(self) -> ScanResult:
        started = time.perf_counter()
        root = DirNode(self.root_path)
        nodes = [root]
        stack = [(root, self.root_path)]
        while stack:
            node, path = stack.pop()
            self._tick(path)
            for child in self._scan_dir(node, path):
                nodes.append(child[0])
                stack.append(child)

        # Ei mappe kjem alltid etter forelderen sin i lista, så baklengs gjev rette summar.
        for node in reversed(nodes):
            if node.parent is not None:
                node.parent.file_count += node.file_count
                node.parent.size += node.size
                node.parent.allocated += node.allocated

        if self.on_progress:
            self.on_progress(Progress(self.files, self.allocated, self.root_path))
        return ScanResult(
            root=root,
            extensions=self.extensions,
            top_files=[item[2] for item in sorted(self.top, key=lambda t: (-t[0], t[1]))],
            recorded_files=self.recorded,
            record_min_size=self.record_min_size,
            errors=self.errors,
            skipped_mounts=self.skipped_mounts,
            skipped_cloud_dirs=self.skipped_cloud_dirs,
            duration=time.perf_counter() - started,
        )

    def _tick(self, path: str) -> None:
        if self.cancel is not None and self.cancel.is_set():
            raise ScanCancelled
        if self.on_progress:
            now = time.monotonic()
            if now >= self.next_report:
                self.next_report = now + _PROGRESS_INTERVAL
                self.on_progress(Progress(self.files, self.allocated, path))

    def _scan_dir(self, node: DirNode, path: str) -> list[tuple[DirNode, str]]:
        subdirs = []
        try:
            with os.scandir(path) as entries:
                for index, entry in enumerate(entries, 1):
                    if index % 1000 == 0:
                        self._tick(path)
                    try:
                        if entry.is_symlink() or entry.is_junction():
                            continue
                        st = entry.stat(follow_symlinks=False)
                    except OSError as error:
                        self._add_error(entry.path, error)
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if self._should_enter(entry.path, st):
                            child = DirNode(entry.name, node)
                            node.children.append(child)
                            subdirs.append((child, entry.path))
                    elif stat.S_ISREG(st.st_mode):
                        self._add_file(node, entry, st)
        except OSError as error:
            self._add_error(path, error)
        return subdirs

    def _should_enter(self, path: str, st: os.stat_result) -> bool:
        # Windows gjev ikkje st_dev her, men der er monterte mapper "junctions".
        other_disk = not IS_WINDOWS and st.st_dev not in self.devices
        # Datavolumet er alt synleg via /Users, /Applications osv.
        if other_disk or (IS_MACOS and path == MACOS_VOLUMES):
            self.skipped_mounts.append(path)
            return False
        # Å liste ei slik mappe på macOS kan starte nedlasting.
        if IS_MACOS and is_cloud_only(st):
            self.skipped_cloud_dirs.append(path)
            return False
        return True

    def _add_file(self, node: DirNode, entry: os.DirEntry[str], st: os.stat_result) -> None:
        # Windows set st_nlink til 0 her, så harde lenkjer blir berre fanga opp på macOS/Linux.
        if st.st_nlink > 1:
            key = (st.st_dev, st.st_ino)
            if key in self.seen_links:
                return
            self.seen_links.add(key)

        size = st.st_size
        allocated = allocated_size(entry.path, st)
        self.files += 1
        self.allocated += allocated
        node.file_count += 1
        node.size += size
        node.allocated += allocated

        ext = extension_of(entry.name)
        stats = self.extensions.get(ext)
        if stats is None:
            stats = self.extensions[ext] = Stats()
        stats.count += 1
        stats.size += size
        stats.allocated += allocated

        is_large = max(size, allocated) >= self.record_min_size
        is_top = self.top_count > 0 and (
            len(self.top) < self.top_count or allocated > self.top[0][0]
        )
        if not (is_large or is_top):
            return
        record = FileRecord(node, entry.name, size, allocated, is_cloud_only(st))
        if is_large:
            self.recorded.append(record)
        if is_top:
            item = (allocated, self.files, record)
            if len(self.top) < self.top_count:
                heapq.heappush(self.top, item)
            else:
                heapq.heapreplace(self.top, item)

    def _add_error(self, path: str, error: OSError) -> None:
        self.errors.append(ScanError(path, error.strerror or str(error)))
