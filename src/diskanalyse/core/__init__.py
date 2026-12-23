"""Kjernen: all logikk som terminal-appen og GUI-en deler."""

from .categories import Category, categorize
from .disks import Disk, list_disks
from .models import DirNode, FileRecord, ScanError, ScanResult, Stats
from .scanner import Progress, ScanCancelled, scan

__all__ = [
    "Category",
    "DirNode",
    "Disk",
    "FileRecord",
    "Progress",
    "ScanCancelled",
    "ScanError",
    "ScanResult",
    "Stats",
    "categorize",
    "list_disks",
    "scan",
]
