"""The runtime handle: models made ready on this machine and run on its CPU or GPU."""

from __future__ import annotations

import codecs
import ctypes
import json
import os
import queue
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Sequence

from . import _native
from .errors import CavRuntimeError, from_json

#: The model catalog Bit Lake Lab's apps use. With it, a model is named by its catalog id
#: ("smollm-135m", "gemma-3-1b-it"...): the runtime downloads it from its publisher
#: (Ollama, Hugging Face), checks it, converts it on this machine and caches it.
DEFAULT_CATALOG = "https://cavchat-api.bitlakelab.com/v1/models/catalog"

Json = dict[str, Any]
Messages = Sequence[Mapping[str, Any]]


def runtime_version() -> str:
    """The version of the runtime library this package loads (for instance ``0.11.0``)."""
    v = _native.lib().cavs_mesh_version()
    return v.decode("utf-8") if v else ""


def default_data_dir() -> Path:
    """Where models are kept unless ``data_dir`` says otherwise: the user's cache folder."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "cav-runtime"


def _request(request: Mapping[str, Any] | Messages, params: Mapping[str, Any]) -> Json:
    if isinstance(request, Mapping):
        body = dict(request)
    else:
        body = {"messages": list(request)}
    body.update(params)
    return body


def _enc(value: Any) -> bytes:
    return (value if isinstance(value, str) else json.dumps(value)).encode("utf-8")


class Runtime:
    """An open runtime. Close it (or use ``with``) to free its memory.

    Calls may come from several threads at once. ``close`` waits for the calls in flight
    and refuses those after it.

    :param data_dir: where models are cached; :func:`default_data_dir` when left out.
    :param catalog: a catalog v5 (URL, ``file://`` URL or path), by default
        :data:`DEFAULT_CATALOG`; ``None`` for none.
    :param source: a CAVS DB model source: a server's URL, ``https://host/r/<repo>``, a
        static export's URL or a directory. Left out, models come from ``catalog`` only.
    :param token: bearer token for ``source``.
    :param requires: trust rules a model must meet, such as ``["signed-by <hex key>"]``.
    :param gateway: a gateway that :meth:`chat_or_escalate` hands questions to.
    :param gateway_token: bearer token for ``gateway``.
    :param config: more configuration keys, passed to the runtime as they are.
    """

    def __init__(
        self,
        data_dir: str | os.PathLike[str] | None = None,
        *,
        catalog: str | None = DEFAULT_CATALOG,
        source: str | None = None,
        token: str | None = None,
        requires: Sequence[str] | None = None,
        gateway: str | None = None,
        gateway_token: str | None = None,
        config: Mapping[str, Any] | None = None,
    ) -> None:
        root = Path(data_dir) if data_dir else default_data_dir()
        placeholder = source is None
        if source is None:
            # The runtime needs a CAVS DB source; with none, an empty folder stands in,
            # and models come from the catalog alone.
            (root / "source").mkdir(parents=True, exist_ok=True)
            source = str(root / "source")
        self._catalog_only = placeholder
        cfg: Json = {"data_dir": str(root)}
        for key, value in (
            ("catalog", catalog),
            ("source", source),
            ("cavs_token", token),
            ("requires", list(requires) if requires else None),
            ("gateway", gateway),
            ("gateway_token", gateway_token),
        ):
            if value is not None:
                cfg[key] = value
        if config:
            cfg.update(config)
        Path(cfg["data_dir"]).mkdir(parents=True, exist_ok=True)
        self.config: Json = cfg
        err = ctypes.c_void_p()
        handle = _native.lib().cavs_mesh_open(_enc(cfg), ctypes.byref(err))
        if not handle:
            raise from_json(_native.take_string(err.value))
        self._handle: int | None = handle
        self._active = 0
        self._cond = threading.Condition()

    # -- lifecycle ----------------------------------------------------------------

    def close(self) -> None:
        """Free the runtime once the calls in flight have returned. Safe to call twice."""
        with self._cond:
            handle, self._handle = self._handle, None
            if handle is None:
                return
            while self._active:
                self._cond.wait()
        _native.lib().cavs_mesh_close(handle)

    @property
    def closed(self) -> bool:
        return self._handle is None

    def __enter__(self) -> "Runtime":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def _call(self, name: str, *args: Any) -> Json:
        with self._cond:
            if self._handle is None:
                raise CavRuntimeError("the runtime is closed", "MESH-E-INVALID")
            handle = self._handle
            self._active += 1
        try:
            err = ctypes.c_void_p()
            ptr = getattr(_native.lib(), name)(handle, *args, ctypes.byref(err))
            if not ptr:
                raise from_json(_native.take_string(err.value))
            return json.loads(_native.take_string(ptr) or "null")
        finally:
            with self._cond:
                self._active -= 1
                self._cond.notify_all()

    # -- models -------------------------------------------------------------------

    def sources_catalog(self) -> Json:
        """The catalog set with ``catalog``, checked against its signing key, with what is
        installed, what has an update and what this runtime cannot run."""
        return self._call("cavs_mesh_sources_catalog")

    def catalog(self) -> Json:
        """What the CAVS DB ``source`` offers, each model at its latest version."""
        return self._call("cavs_mesh_catalog")

    def license_text(self, model_id: str) -> str | None:
        """The licence of a catalog model, as its publisher writes it."""
        return self._call("cavs_mesh_license", _enc(model_id)).get("text")

    def read_file(self, key: str) -> Json:
        """A file the ``source`` publishes beside its models: ``{"key", "bytes", "text"}``,
        or ``"data"`` (base64) for anything that is not UTF-8."""
        return self._call("cavs_mesh_read_file", _enc(key))

    def ensure(
        self,
        model: str,
        *,
        on_progress: Callable[[Json], bool | None] | None = None,
        update: bool = False,
        device: str | None = None,
        threads: int | None = None,
        context: int | None = None,
        engine: str | None = None,
        options: Mapping[str, Any] | None = None,
    ) -> Json:
        """Make ``model`` ready: download what is missing, check it, convert it, load it.

        ``on_progress`` receives events such as ``{"model", "phase": "download", "done",
        "total"}``; return ``False`` from it to stop (raises
        :class:`~cav_runtime.CancelledError`; what was downloaded stays for next time).

        :param update: install the catalog's later version when there is one.
        :param device: ``"cpu"``, ``"gpu"`` or ``"auto"``.
        :param threads: CPU threads.
        :param context: context length, in positions.
        :param engine: an engine by name (``"native"``, ``"llama"``...).
        """
        opts: Json = dict(options or {})
        for key, value in (("device", device), ("threads", threads), ("context", context), ("engine", engine)):
            if value is not None:
                opts[key] = value
        if update:
            opts["update"] = True

        failure: list[BaseException] = []

        def on_event(text: bytes | None, _user: Any) -> int:
            if on_progress is None:
                return 1
            try:
                return 0 if on_progress(json.loads(text or b"{}")) is False else 1
            except BaseException as e:  # keep it for the caller, stop the download
                failure.append(e)
                return 0

        callback = _native.OnEvent(on_event)
        try:
            return self._call("cavs_mesh_ensure_progress", _enc(model), _enc(opts), callback, None)
        except CavRuntimeError as e:
            if failure:
                raise failure[0]
            if e.code == "MESH-E-NOT-FOUND" and self._catalog_only:
                raise CavRuntimeError(f"{model!r} is not in the catalog", e.code, e.type) from e
            raise

    def installed(self) -> Json:
        """The models on this machine and the bytes the cache takes."""
        return self._call("cavs_mesh_installed")

    def remove(self, model: str) -> Json:
        """Unload ``model`` and delete what of it no other model shares:
        ``{"removed", "bytes_freed"}``."""
        return self._call("cavs_mesh_remove", _enc(model))

    def unload(self, model: str) -> Json:
        """Free ``model``'s memory; its files stay."""
        return self._call("cavs_mesh_unload", _enc(model))

    def device_info(self) -> Json:
        """The runtime's version and engines, and this machine's CPU, GPUs and memory."""
        return self._call("cavs_mesh_device_info")

    # -- running models -----------------------------------------------------------

    def chat(
        self,
        model: str,
        request: Mapping[str, Any] | Messages,
        *,
        on_text: Callable[[str], bool | None] | None = None,
        **params: Any,
    ) -> Json:
        """Answer a chat: an OpenAI chat request, or just its ``messages``.

        Keyword arguments go into the request (``max_tokens=64``, ``temperature=0``,
        ``session="..."``, ``tools=[...]``). Returns an OpenAI chat response, with the
        runtime's timings under ``"mesh"``.

        With ``on_text``, the answer is handed over piece by piece as the model writes it;
        return ``False`` from it to stop (``finish_reason`` is then ``"cancelled"``).
        """
        body = _request(request, params)
        if on_text is None:
            return self._call("cavs_mesh_chat", _enc(model), _enc(body))
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        failure: list[BaseException] = []

        def on_piece(text: bytes | None, _user: Any) -> int:
            try:
                piece = decoder.decode(text or b"")
                return 0 if piece and on_text(piece) is False else 1
            except BaseException as e:
                failure.append(e)
                return 0

        callback = _native.OnText(on_piece)
        response = self._call("cavs_mesh_chat_stream", _enc(model), _enc(body), callback, None)
        if failure:
            raise failure[0]
        return response

    def chat_stream(self, model: str, request: Mapping[str, Any] | Messages, **params: Any) -> "ChatStream":
        """Iterate over the answer's text as the model writes it::

            with rt.chat_stream("smollm-135m", [{"role": "user", "content": "Hi"}]) as s:
                for piece in s:
                    print(piece, end="", flush=True)
            print(s.response["usage"])

        Leaving the loop early stops the model.
        """
        return ChatStream(self, model, _request(request, params))

    def chat_or_escalate(
        self, local: str, remote: str, request: Mapping[str, Any] | Messages, threshold: float = 0.5, **params: Any
    ) -> Json:
        """Answer with the ``local`` model, or with ``remote`` on the gateway when the
        local answer's confidence is below ``threshold``."""
        body = _request(request, params)
        return self._call(
            "cavs_mesh_chat_or_escalate", _enc(local), _enc(remote), _enc(body), ctypes.c_float(threshold)
        )

    def reset_session(self, session: str) -> bool:
        """Forget the context a chat ``session`` kept."""
        return bool(self._call("cavs_mesh_session_reset", _enc(session)).get("reset"))

    def embed(self, model: str, input: str | Sequence[Any] | Mapping[str, Any]) -> Json:
        """Embeddings: an OpenAI embeddings request, or just its ``input`` (a string or
        a list). Returns an OpenAI embeddings response."""
        body = dict(input) if isinstance(input, Mapping) else {"input": input}
        return self._call("cavs_mesh_embed", _enc(model), _enc(body))

    def transcribe(self, model: str, request: Mapping[str, Any]) -> Json:
        """Speech to text: ``{"audio": {"data": "<base64 WAV>"}, "timestamps": True}``."""
        return self._call("cavs_mesh_transcribe", _enc(model), _enc(request))

    def speak(self, model: str, text: str, *, voice: str | None = None, speed: float = 1.0) -> Json:
        """Text to speech: ``{"audio": {"data": "<base64 WAV>", "sample_rate"}, "voices"}``."""
        body: Json = {"input": text, "speed": speed}
        if voice:
            body["voice"] = voice
        return self._call("cavs_mesh_speak", _enc(model), _enc(body))

    def segment(self, model: str, request: Mapping[str, Any]) -> Json:
        """Interactive segmentation: an image and the points or strokes on it."""
        return self._call("cavs_mesh_segment", _enc(model), _enc(request))

    def decide(self, model: str, request: Mapping[str, Any]) -> Json:
        """Typed decisions: a probability for every option, and no text generated.
        ``{"state": "I was charged twice.", "questions": {"team": {"type": "choice",
        "criteria": ["billing", "shipping"]}}}`` answers ``{"answers": {"team": {"choice":
        "billing", "probabilities": {...}, "confidence": 0.9}}}``. A question's type is
        ``choice``, ``noul`` (yes or no) or ``score``. For decision models and chat models."""
        return self._call("cavs_mesh_decide", _enc(model), _enc(request))

    def infer(self, model: str, inputs: Mapping[str, Any]) -> Json:
        """Run a tensor model (ONNX): ``{"x": {"dtype": "f32", "shape": [...], "data": [...]}}``."""
        return self._call("cavs_mesh_infer", _enc(model), _enc(inputs))


class ChatStream(Iterator[str]):
    """The text of a chat answer as the model writes it. After the loop, ``response``
    holds the whole OpenAI response."""

    def __init__(self, runtime: Runtime, model: str, request: Json) -> None:
        self.response: Json | None = None
        self._queue: "queue.Queue[tuple[str, Any]]" = queue.Queue()
        self._stop = threading.Event()
        self._done = False
        self._thread = threading.Thread(target=self._run, args=(runtime, model, request), daemon=True)
        self._thread.start()

    def _run(self, runtime: Runtime, model: str, request: Json) -> None:
        def on_text(piece: str) -> bool:
            if self._stop.is_set():
                return False
            self._queue.put(("text", piece))
            return True

        try:
            self.response = runtime.chat(model, request, on_text=on_text)
        except BaseException as e:
            self._queue.put(("error", e))
        finally:
            self._queue.put(("end", None))

    def __iter__(self) -> "ChatStream":
        return self

    def __next__(self) -> str:
        if self._done:
            raise StopIteration
        kind, value = self._queue.get()
        if kind == "text":
            return value
        self._done = True
        if kind == "error":
            raise value
        raise StopIteration

    def close(self) -> None:
        """Stop the model (if it is still writing) and wait for it."""
        self._stop.set()
        while not self._done:
            try:
                next(self)
            except StopIteration:
                break
            except CavRuntimeError:
                break
        self._thread.join()

    def __enter__(self) -> "ChatStream":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
