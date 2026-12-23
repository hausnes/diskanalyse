"""Finn diskane brukaren kan velje mellom."""

from dataclasses import dataclass

import psutil

from .platform_info import IS_MACOS, MACOS_VOLUMES

# Skrivebeskytta pakkebilete (snap o.l.), ikkje ekte diskar.
_IGNORED_FILESYSTEMS = {"squashfs", "devfs", "autofs"}


@dataclass(slots=True, frozen=True)
class Disk:
    device: str
    mountpoint: str
    filesystem: str
    total: int
    used: int
    free: int


def list_disks() -> list[Disk]:
    disks: dict[str, Disk] = {}
    for part in psutil.disk_partitions(all=False):
        if _is_hidden(part):
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue  # Til dømes ein tom kortlesar.
        if usage.total == 0:
            continue
        used = usage.used
        if IS_MACOS and part.fstype == "apfs":
            # APFS-volum deler plass, så "brukt" må gjelde heile disken.
            used = usage.total - usage.free
        disks[part.mountpoint] = Disk(
            part.device, part.mountpoint, part.fstype, usage.total, used, usage.free
        )
    return sorted(disks.values(), key=lambda disk: disk.mountpoint)


def _is_hidden(part) -> bool:
    if not part.fstype or part.fstype in _IGNORED_FILESYSTEMS:
        return True
    if IS_MACOS:
        options = part.opts.split(",")
        return part.mountpoint.startswith(MACOS_VOLUMES + "/") or "dontbrowse" in options
    return False
