"""Loads the runtime's shared library and declares its C functions (cavs_mesh.h)."""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import CFUNCTYPE, POINTER, c_char_p, c_float, c_int, c_void_p
from pathlib import Path

LIBRARY_ENV = "CAV_RUNTIME_LIBRARY"

if sys.platform == "darwin":
    LIBRARY_NAME = "libmesh_ffi.dylib"
elif os.name == "nt":
    LIBRARY_NAME = "mesh_ffi.dll"
else:
    LIBRARY_NAME = "libmesh_ffi.so"

#: int (*)(const char *text, void *user): return 0 to stop.
OnText = CFUNCTYPE(c_int, c_char_p, c_void_p)
#: int (*)(const char *json, void *user): return 0 to stop.
OnEvent = CFUNCTYPE(c_int, c_char_p, c_void_p)

_lib: ctypes.CDLL | None = None


def library_path() -> Path:
    """The library this package loads: $CAV_RUNTIME_LIBRARY, else the one it ships."""
    override = os.environ.get(LIBRARY_ENV)
    if override:
        return Path(override)
    return Path(__file__).resolve().parent / "_lib" / LIBRARY_NAME


def _declare(lib: ctypes.CDLL) -> None:
    err = POINTER(c_void_p)
    sigs = {
        "cavs_mesh_open": (c_void_p, [c_char_p, err]),
        "cavs_mesh_close": (None, [c_void_p]),
        "cavs_mesh_free_string": (None, [c_void_p]),
        "cavs_mesh_version": (c_char_p, []),
        "cavs_mesh_ensure": (c_void_p, [c_void_p, c_char_p, err]),
        "cavs_mesh_ensure_with": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
        "cavs_mesh_ensure_progress": (c_void_p, [c_void_p, c_char_p, c_char_p, OnEvent, c_void_p, err]),
        "cavs_mesh_infer": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
        "cavs_mesh_chat": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
        "cavs_mesh_chat_stream": (c_void_p, [c_void_p, c_char_p, c_char_p, OnText, c_void_p, err]),
        "cavs_mesh_chat_or_escalate": (c_void_p, [c_void_p, c_char_p, c_char_p, c_char_p, c_float, err]),
        "cavs_mesh_catalog": (c_void_p, [c_void_p, err]),
        "cavs_mesh_sources_catalog": (c_void_p, [c_void_p, err]),
        "cavs_mesh_license": (c_void_p, [c_void_p, c_char_p, err]),
        "cavs_mesh_read_file": (c_void_p, [c_void_p, c_char_p, err]),
        "cavs_mesh_installed": (c_void_p, [c_void_p, err]),
        "cavs_mesh_remove": (c_void_p, [c_void_p, c_char_p, err]),
        "cavs_mesh_unload": (c_void_p, [c_void_p, c_char_p, err]),
        "cavs_mesh_embed": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
        "cavs_mesh_session_reset": (c_void_p, [c_void_p, c_char_p, err]),
        "cavs_mesh_device_info": (c_void_p, [c_void_p, err]),
        "cavs_mesh_transcribe": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
        "cavs_mesh_speak": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
        "cavs_mesh_segment": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
        "cavs_mesh_decide": (c_void_p, [c_void_p, c_char_p, c_char_p, err]),
    }
    for name, (restype, argtypes) in sigs.items():
        fn = getattr(lib, name)
        fn.restype = restype
        fn.argtypes = argtypes


def lib() -> ctypes.CDLL:
    """The loaded library (loaded on first use)."""
    global _lib
    if _lib is None:
        path = library_path()
        if not path.exists():
            raise OSError(
                f"cav-runtime: native library not found at {path}. This wheel has no runtime "
                f"for this platform; set {LIBRARY_ENV} to the path of {LIBRARY_NAME}."
            )
        if os.name == "nt":
            os.add_dll_directory(str(path.parent))
        loaded = ctypes.CDLL(str(path))
        _declare(loaded)
        _lib = loaded
    return _lib


def take_string(ptr: int | None) -> str | None:
    """Copy a string the runtime returned and free it."""
    if not ptr:
        return None
    try:
        return ctypes.string_at(ptr).decode("utf-8")
    finally:
        lib().cavs_mesh_free_string(ptr)
