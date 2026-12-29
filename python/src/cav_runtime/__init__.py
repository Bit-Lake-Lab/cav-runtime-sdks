"""CAV Runtime for Python: AI models downloaded, checked and run on this machine.

    import cav_runtime

    with cav_runtime.Runtime() as rt:
        rt.ensure("smollm-135m")
        reply = rt.chat("smollm-135m", [{"role": "user", "content": "Hello!"}], max_tokens=64)
        print(reply["choices"][0]["message"]["content"])
"""

from ._native import LIBRARY_ENV, library_path
from ._runtime import DEFAULT_CATALOG, ChatStream, Runtime, default_data_dir, runtime_version
from .errors import CancelledError, CavRuntimeError

__version__ = "0.4.0"

__all__ = [
    "DEFAULT_CATALOG",
    "LIBRARY_ENV",
    "CancelledError",
    "CavRuntimeError",
    "ChatStream",
    "Runtime",
    "__version__",
    "default_data_dir",
    "library_path",
    "runtime_version",
]
