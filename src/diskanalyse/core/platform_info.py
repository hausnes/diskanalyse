"""Skilnader mellom operativsystema når det gjeld filinformasjon."""

import os
import stat
import struct
import sys

IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"

MACOS_VOLUMES = "/System/Volumes"
MACOS_DATA_VOLUME = "/System/Volumes/Data"

# macOS: innhaldet ligg berre i skya (SF_DATALESS).
_SF_DATALESS = 0x40000000

# Windows: FILE_ATTRIBUTE_OFFLINE, _RECALL_ON_OPEN og _RECALL_ON_DATA_ACCESS.
_WIN_CLOUD = 0x1000 | 0x40000 | 0x400000
# Attributt som gjer at plassbruken kan vere mindre enn storleiken.
_WIN_SPECIAL_SIZE = (
    _WIN_CLOUD
    | stat.FILE_ATTRIBUTE_COMPRESSED
    | stat.FILE_ATTRIBUTE_SPARSE_FILE
    | stat.FILE_ATTRIBUTE_REPARSE_POINT
)
_WIN_CLUSTER = 4096  # Standard på NTFS.


def is_cloud_only(st: os.stat_result) -> bool:
    if IS_MACOS:
        return bool(st.st_flags & _SF_DATALESS)
    if IS_WINDOWS:
        return bool(st.st_file_attributes & _WIN_CLOUD)
    return False


def allocated_size(path: str, st: os.stat_result) -> int:
    """Plassen fila faktisk tek på disken. På Windows er dette eit godt overslag."""
    if not IS_WINDOWS:
        return st.st_blocks * 512
    if st.st_file_attributes & _WIN_SPECIAL_SIZE:
        size = _windows_compressed_size(path)
        if size is not None:
            return size
    return -(-st.st_size // _WIN_CLUSTER) * _WIN_CLUSTER


def _windows_compressed_size(path: str) -> int | None:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_size = kernel32.GetCompressedFileSizeW
    get_size.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    get_size.restype = wintypes.DWORD
    high = wintypes.DWORD()
    ctypes.set_last_error(0)
    low = get_size(path, ctypes.byref(high))
    if low == 0xFFFFFFFF and ctypes.get_last_error():
        return None
    return (high.value << 32) | low


def allowed_devices(root: str) -> set[int]:
    """Einingane skanninga kan gå inn på når ho startar i `root`."""
    devices = {os.stat(root).st_dev}
    if IS_MACOS:
        # Systemdisken er delt i to volum som macOS viser som eitt.
        try:
            system_pair = {os.stat("/").st_dev, os.stat(MACOS_DATA_VOLUME).st_dev}
        except OSError:
            return devices
        if devices & system_pair:
            devices |= system_pair
    return devices


def clone_id(path: str) -> int | None:
    """ID for dataa til ei APFS-fil. Filer med same ID deler plass på disken."""
    if not IS_MACOS:
        return None
    import ctypes

    getattrlist = ctypes.CDLL(None, use_errno=True).getattrlist
    # struct attrlist med ATTR_CMNEXT_CLONEID i forkattr, sjå getattrlist(2).
    request = ctypes.create_string_buffer(struct.pack("=HHIIIII", 5, 0, 0, 0, 0, 0, 0x100), 24)
    reply = ctypes.create_string_buffer(12)
    # FSOPT_ATTR_CMN_EXTENDED | FSOPT_NOFOLLOW
    options = ctypes.c_ulong(0x20 | 0x1)
    if getattrlist(os.fsencode(path), request, reply, ctypes.c_size_t(12), options) != 0:
        return None
    length, value = struct.unpack("=IQ", reply.raw)
    return value if length == 12 and value else None
