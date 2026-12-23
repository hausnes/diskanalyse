import os
from collections import namedtuple

from diskanalyse.core import disks
from diskanalyse.core.disks import list_disks

Part = namedtuple("Part", "device mountpoint fstype opts")
Usage = namedtuple("Usage", "total used free percent")


def test_lists_real_disks():
    found = list_disks()
    assert len({d.mountpoint for d in found}) == len(found)
    for disk in found:
        assert os.path.isdir(disk.mountpoint)
        assert disk.total > 0


def test_macos_hides_internal_volumes(monkeypatch):
    parts = [
        Part("/dev/disk3s1s1", "/", "apfs", "ro"),
        Part("/dev/disk3s5", "/System/Volumes/Data", "apfs", "rw"),
        Part("/dev/disk3s3", "/Volumes/Recovery", "apfs", "rw,dontbrowse"),
        Part("/dev/disk5s1", "/Volumes/USB", "exfat", "rw"),
    ]
    monkeypatch.setattr(disks, "IS_MACOS", True)
    monkeypatch.setattr(disks.psutil, "disk_partitions", lambda all: parts)
    monkeypatch.setattr(disks.psutil, "disk_usage", lambda path: Usage(100, 10, 40, 10))
    found = list_disks()
    assert [(d.mountpoint, d.used) for d in found] == [("/", 60), ("/Volumes/USB", 10)]


def test_unreadable_and_empty_drives_are_ignored(monkeypatch):
    parts = [Part("D:", "D:\\", "", "cdrom"), Part("E:", "E:\\", "NTFS", "rw")]

    def fail(path):
        raise PermissionError

    monkeypatch.setattr(disks.psutil, "disk_partitions", lambda all: parts)
    monkeypatch.setattr(disks.psutil, "disk_usage", fail)
    assert list_disks() == []
