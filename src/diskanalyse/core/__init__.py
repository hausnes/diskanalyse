"""Kjernen: all logikk som terminal-appen og GUI-en deler."""

from .categories import Category, categorize
from .disks import Disk, list_disks
from .duplicates import (
    DuplicateGroup,
    DuplicateProgress,
    DuplicateResult,
    find_duplicates,
)
from .models import DirNode, FileRecord, ScanError, ScanResult, Stats
from .scanner import Progress, ScanCancelled, scan

__all__ = [
    "Category",
    "DirNode",
    "Disk",
    "DuplicateGroup",
    "DuplicateProgress",
    "DuplicateResult",
    "FileRecord",
    "Progress",
    "ScanCancelled",
    "ScanError",
    "ScanResult",
    "Stats",
    "categorize",
    "find_duplicates",
    "list_disks",
    "scan",
]
