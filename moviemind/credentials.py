"""Store the TMDB key encrypted with Windows DPAPI (bound to the current Windows user)."""
import os
import sys
from pathlib import Path

from .paths import data_dir


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    blob_pointer = ctypes.POINTER(Blob)
    function.argtypes = [blob_pointer, ctypes.c_void_p, blob_pointer, ctypes.c_void_p,
                         ctypes.c_void_p, wintypes.DWORD, blob_pointer]
    function.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    # Flag 1 = CRYPTPROTECT_UI_FORBIDDEN
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel32.LocalFree(result.data)


def _file() -> Path:
    return data_dir() / "tmdb_key.bin"


def save_api_key(key: str) -> None:
    if not key:
        _file().unlink(missing_ok=True)
        return
    data = key.encode("utf-8")
    if sys.platform == "win32":
        data = _dpapi(data, True)
    _file().write_bytes(data)
    if sys.platform != "win32":
        os.chmod(_file(), 0o600)  # development platforms only; not encrypted


def load_api_key() -> str:
    try:
        data = _file().read_bytes()
        if sys.platform == "win32":
            data = _dpapi(data, False)
        return data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
