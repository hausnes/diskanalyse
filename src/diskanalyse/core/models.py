"""Datatypane som ei skanning gjev tilbake."""

import heapq
import os
from collections.abc import Iterator
from dataclasses import dataclass, field

from .categories import Category, categorize


@dataclass(slots=True)
class Stats:
    count: int = 0
    size: int = 0
    allocated: int = 0


@dataclass(slots=True, frozen=True)
class FileRecord:
    parent: "DirNode"
    name: str
    size: int
    allocated: int
    is_cloud_only: bool = False

    @property
    def path(self) -> str:
        return os.path.join(self.parent.path, self.name)


@dataclass(slots=True, eq=False)
class DirNode:
    """Ei mappe. Etter skanninga gjeld tala heile mappetreet under henne."""

    name: str  # Rotmappa har heile stien som namn.
    parent: "DirNode | None" = field(default=None, repr=False)
    children: list["DirNode"] = field(default_factory=list, repr=False)
    file_count: int = 0
    size: int = 0
    allocated: int = 0

    @property
    def path(self) -> str:
        parts = []
        node = self
        while node is not None:
            parts.append(node.name)
            node = node.parent
        return os.path.join(*reversed(parts))

    def walk(self) -> Iterator["DirNode"]:
        stack = [self]
        while stack:
            node = stack.pop()
            yield node
            stack.extend(node.children)


@dataclass(slots=True, frozen=True)
class ScanError:
    path: str
    reason: str


@dataclass(slots=True)
class ScanResult:
    root: DirNode
    extensions: dict[str, Stats]
    # Dei største filene uansett storleik, størst først.
    top_files: list[FileRecord]
    # Alle filer på minst record_min_size byte. Grunnlag for store filer og duplikatsøk.
    recorded_files: list[FileRecord]
    record_min_size: int
    errors: list[ScanError]
    # Mapper på andre diskar, og skymapper som ikkje er lasta ned.
    skipped_mounts: list[str]
    skipped_cloud_dirs: list[str]
    duration: float

    def categories(self) -> dict[Category, Stats]:
        """Statistikk per kategori, størst plassbruk først."""
        totals: dict[Category, Stats] = {}
        for ext, stats in self.extensions.items():
            total = totals.setdefault(categorize(ext), Stats())
            total.count += stats.count
            total.size += stats.size
            total.allocated += stats.allocated
        return dict(sorted(totals.items(), key=lambda item: item[1].allocated, reverse=True))

    def largest_files(self, limit: int = 50) -> list[FileRecord]:
        """Dei største filene. Kan ikkje gje fleire enn top_files inneheld."""
        return self.top_files[:limit]

    def largest_dirs(self, limit: int = 50) -> list[DirNode]:
        """Dei største mappene, medrekna undermapper. Rotmappa er ikkje med."""
        dirs = (node for node in self.root.walk() if node is not self.root)
        return heapq.nlargest(limit, dirs, key=lambda node: node.allocated)

    def files_over(self, threshold: int) -> list[FileRecord]:
        """Alle filer som tek minst `threshold` byte på disken, størst først."""
        if threshold < self.record_min_size:
            raise ValueError(f"Grensa kan ikkje vere under {self.record_min_size} byte")
        found = [f for f in self.recorded_files if f.allocated >= threshold]
        return sorted(found, key=lambda f: f.allocated, reverse=True)
