"""Det terminal-appen og GUI-en viser likt: mappeinnhald, tekstar og merknader."""

import errno
import os
from collections import defaultdict
from dataclasses import dataclass

from .core import DirNode, DuplicateProgress, DuplicateResult, FileRecord, ScanResult
from .core.platform_info import IS_MACOS
from .formatting import clean, format_count, format_size, parse_size

MAX_ROWS = 1000

DUPLICATE_HINT = (
    "Søket les innhaldet i filene og kan ta tid. "
    "Kopiar inne i program og systemmapper bør få liggje."
)


@dataclass(slots=True, frozen=True)
class FolderItem:
    """Ei undermappe, ei stor fil, eller alt det andre i ei mappe slått saman."""

    label: str
    allocated: int
    file_count: int
    folder: DirNode | None = None
    file: FileRecord | None = None


class ResultView:
    def __init__(self, result: ScanResult) -> None:
        self.result = result
        self._files_by_dir: dict[int, list[FileRecord]] = defaultdict(list)
        for record in result.recorded_files:
            self._files_by_dir[id(record.parent)].append(record)

    def folder_items(self, node: DirNode, limit: int = MAX_ROWS) -> list[FolderItem]:
        """Innhaldet i ei mappe, størst først. Summen er alltid lik heile mappa."""
        items = [
            FolderItem(clean(d.name) + os.sep, d.allocated, d.file_count, folder=d)
            for d in node.children
        ]
        items += [
            FolderItem(clean(f.name), f.allocated, 1, file=f)
            for f in self._files_by_dir.get(id(node), [])
        ]
        items.sort(key=lambda item: item.allocated, reverse=True)
        shown = items[:limit]
        rest_count = node.file_count - sum(item.file_count for item in shown)
        if rest_count:
            label = "(resten)" if len(items) > limit else "(mindre filer)"
            rest_size = node.allocated - sum(item.allocated for item in shown)
            shown.append(FolderItem(label, rest_size, rest_count))
        return shown

    def summary(self) -> str:
        root = self.result.root
        seconds = f"{self.result.duration:.1f}".replace(".", ",")
        return (
            f"{clean(root.path)}: {format_size(root.allocated)} i "
            f"{format_count(root.file_count)} filer, skanna på {seconds} s"
        )

    def large_files_summary(self, limit: int) -> str:
        # Under denne grensa er ikkje alle filene tekne vare på.
        large = self.result.files_over(max(limit, self.result.record_min_size))
        total = sum(record.allocated for record in large)
        return f"{format_count(len(large))} filer, {format_size(total)} til saman"

    def parse_limit(self, text: str, unit: int, unit_name: str) -> int:
        """Tolkar ei grense brukaren har skrive. Kastar ValueError med ei melding å vise."""
        minimum = self.result.record_min_size
        try:
            limit = parse_size(text, unit)
        except ValueError:
            limit = 0
        if limit < minimum:
            raise ValueError(f"Skriv eit tal i {unit_name}, minst {format_size(minimum)}")
        return limit

    def notes(self) -> list[tuple[str, str]]:
        """Årsak og sti for alt som ikkje er med i tala."""
        result = self.result
        rows = [("Annan disk eller systemvolum", path) for path in result.skipped_mounts]
        rows += [("Ligg berre i skya", path) for path in result.skipped_cloud_dirs]
        rows += [(error.reason, error.path) for error in result.errors]
        return rows

    def notes_hint(self) -> str:
        denied = {os.strerror(errno.EPERM), os.strerror(errno.EACCES)}
        if IS_MACOS and any(error.reason in denied for error in self.result.errors):
            return (
                "Noko kunne ikkje lesast. Gje appen, eller terminalen du startar han frå, "
                "«Full disktilgang» under Systeminnstillingar > Personvern og sikkerheit."
            )
        return "Mapper og filer som ikkje er med i tala."


def duplicate_progress_text(progress: DuplicateProgress) -> str:
    step = "Steg 2 av 2, les heile filer" if progress.is_full_read else "Steg 1 av 2, les prøver"
    return f"{step}: {format_size(progress.done)} av {format_size(progress.total)}"


def duplicate_summary(found: DuplicateResult, shown: int) -> str:
    if found.groups:
        parts = [
            f"{format_count(len(found.groups))} grupper med like filer, "
            f"{format_size(found.reclaimable)} å spare."
        ]
    else:
        parts = ["Fann ingen duplikat."]
    if shown < len(found.groups):
        parts.append(f"Viser dei {format_count(shown)} største gruppene.")
    if found.errors:
        parts.append(f"{format_count(len(found.errors))} filer kunne ikkje lesast.")
    if found.skipped_cloud:
        parts.append(f"{format_count(found.skipped_cloud)} skyfiler er hoppa over.")
    return " ".join(parts)
