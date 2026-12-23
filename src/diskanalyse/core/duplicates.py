"""Finn filer med heilt likt innhald. Filene blir berre lesne, aldri endra."""

import hashlib
import os
import stat
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .models import FileRecord, ScanError
from .platform_info import clone_id, is_cloud_only
from .scanner import ScanCancelled

_CHUNK = 1024 * 1024
_SAMPLE = 64 * 1024
_PROGRESS_INTERVAL = 0.1


@dataclass(slots=True, frozen=True)
class DuplicateGroup:
    files: list[FileRecord]
    size: int  # Storleiken på kvar fil.
    # Plassen ein frigjer ved å behalde berre éi av filene.
    reclaimable: int


@dataclass(slots=True, frozen=True)
class DuplicateProgress:
    done: int
    total: int
    current_path: str
    # Først les me litt av kvar fil, så heile innhaldet i dei som framleis kan vere like.
    is_full_read: bool


@dataclass(slots=True, frozen=True)
class DuplicateResult:
    groups: list[DuplicateGroup]  # Mest å spare først.
    errors: list[ScanError]
    skipped_cloud: int
    duration: float

    @property
    def reclaimable(self) -> int:
        return sum(group.reclaimable for group in self.groups)


class _FileChanged(OSError):
    def __init__(self) -> None:
        super().__init__("Fila er endra sidan skanninga")


def find_duplicates(
    files: Iterable[FileRecord],
    *,
    min_size: int = 1,
    on_progress: Callable[[DuplicateProgress], None] | None = None,
    cancel: threading.Event | None = None,
) -> DuplicateResult:
    """Finn duplikat blant `files`, normalt `ScanResult.recorded_files`.

    Skyfiler som ikkje er lasta ned, blir hoppa over. Kastar ScanCancelled ved avbrot.
    """
    return _Finder(on_progress, cancel).run(files, max(min_size, 1))


class _Finder:
    def __init__(self, on_progress, cancel):
        self.on_progress = on_progress
        self.cancel = cancel
        self.errors: list[ScanError] = []
        self.skipped_cloud = 0
        self.done = 0
        self.total = 0
        self.is_full_read = False
        self.next_report = 0.0

    def run(self, files: Iterable[FileRecord], min_size: int) -> DuplicateResult:
        started = time.perf_counter()
        by_size: dict[int, list[FileRecord]] = defaultdict(list)
        for record in files:
            if record.size < min_size:
                continue
            if record.is_cloud_only:
                self.skipped_cloud += 1
            else:
                by_size[record.size].append(record)

        candidates = [group for group in by_size.values() if len(group) > 1]
        candidates = self._split(candidates, full=False)
        candidates = self._split(candidates, full=True)

        groups = [
            DuplicateGroup(sorted(group, key=lambda f: f.path), group[0].size, _reclaimable(group))
            for group in candidates
        ]
        groups.sort(key=lambda g: (-g.reclaimable, -g.size, g.files[0].path))
        return DuplicateResult(
            groups, self.errors, self.skipped_cloud, time.perf_counter() - started
        )

    def _split(self, groups: list[list[FileRecord]], *, full: bool) -> list[list[FileRecord]]:
        """Del kvar gruppe etter innhald, og behald berre grupper med minst to filer."""
        self.is_full_read = full
        self.done = 0
        self.total = sum(_read_size(f.size, full) for group in groups for f in group)
        result = []
        for group in groups:
            by_content: dict[bytes, list[FileRecord]] = defaultdict(list)
            seen: set[tuple[int, int]] = set()
            for record in group:
                expected = self.done + _read_size(record.size, full)
                path = record.path
                self._tick(path, force=False)
                try:
                    digest = self._digest(path, record.size, full, seen)
                except OSError as error:
                    self.errors.append(ScanError(path, error.strerror or str(error)))
                    digest = None
                if digest is not None:
                    by_content[digest].append(record)
                self.done = expected
            result.extend(same for same in by_content.values() if len(same) > 1)
        self._tick("", force=True)
        return result

    def _digest(self, path: str, size: int, full: bool, seen: set[tuple[int, int]]) -> bytes | None:
        # Sjekk før opning: å opne ei skyfil kan starte nedlasting.
        before = os.lstat(path)
        if is_cloud_only(before):
            self.skipped_cloud += 1
            return None
        if not stat.S_ISREG(before.st_mode) or before.st_size != size:
            raise _FileChanged
        # To namn på same fil (hard lenkje) er ikkje eit duplikat.
        if before.st_ino:
            key = (before.st_dev, before.st_ino)
            if key in seen:
                return None
            seen.add(key)

        digest = hashlib.sha256()
        with open(path, "rb", buffering=0) as file:
            if not full and size > 2 * _SAMPLE:
                self._read(file, _SAMPLE, digest, path)
                file.seek(size - _SAMPLE)
                self._read(file, _SAMPLE, digest, path)
            else:
                self._read(file, size, digest, path)
            after = os.fstat(file.fileno())
        if (after.st_size, after.st_mtime_ns) != (size, before.st_mtime_ns):
            raise _FileChanged
        return digest.digest()

    def _read(self, file, length: int, digest, path: str) -> None:
        while length > 0:
            chunk = file.read(min(length, _CHUNK))
            if not chunk:
                raise _FileChanged
            digest.update(chunk)
            length -= len(chunk)
            self.done += len(chunk)
            self._tick(path, force=False)

    def _tick(self, path: str, *, force: bool) -> None:
        if self.cancel is not None and self.cancel.is_set():
            raise ScanCancelled
        if self.on_progress:
            now = time.monotonic()
            if force or now >= self.next_report:
                self.next_report = now + _PROGRESS_INTERVAL
                self.on_progress(DuplicateProgress(self.done, self.total, path, self.is_full_read))


def _read_size(size: int, full: bool) -> int:
    return size if full else min(size, 2 * _SAMPLE)


def _reclaimable(group: list[FileRecord]) -> int:
    # APFS-klonar deler data, så ein klon til frigjer ingenting.
    copies: dict[object, int] = {}
    for index, record in enumerate(group):
        clone = clone_id(record.path)
        key = ("fil", index) if clone is None else ("klon", clone)
        copies[key] = max(copies.get(key, 0), record.allocated)
    return sum(copies.values()) - max(copies.values())
