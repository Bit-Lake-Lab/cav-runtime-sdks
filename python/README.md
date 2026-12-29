# cav-runtime

AI models on the user's own machine, from Python: the CAV Runtime downloads a model, checks
it, converts it on the device and runs it on the CPU or the GPU. Chat (streaming, tools,
reasoning), embeddings, speech to text, text to speech and image segmentation, with nothing
sent to a server.

```sh
pip install cav-runtime
```

Wheels for macOS arm64 (13+), Linux x86-64 and arm64 (glibc 2.28+) and Windows x86-64, Python 3.9+.

## Chat

```python
import cav_runtime

with cav_runtime.Runtime() as rt:
    rt.ensure("smollm-135m", on_progress=lambda e: print(e["phase"], e["done"], e["total"]))

    reply = rt.chat("smollm-135m", [{"role": "user", "content": "Hello!"}], max_tokens=64)
    print(reply["choices"][0]["message"]["content"])

    with rt.chat_stream("smollm-135m", [{"role": "user", "content": "Tell me a story."}]) as stream:
        for piece in stream:
            print(piece, end="", flush=True)
    print(stream.response["usage"])
```

Requests and responses follow OpenAI's chat format: `messages`, `max_tokens`, `temperature`,
`top_p`, `top_k`, `seed`, `stop`, `tools`, plus the runtime's own `session` (keeps a
conversation's context so the next turn computes only what is new) and `reasoning`. Keyword
arguments of `chat` go into the request.

Leaving a `with rt.chat_stream(...) as stream:` block early, or calling `stream.close()`, stops
the model (a bare `break` out of the loop does not); so does returning `False` from `on_text` in
`chat(..., on_text=...)` or from `on_progress` in `ensure`.

## Models

```python
catalog = rt.sources_catalog()            # the catalog: ids, capabilities, sizes, licences
small = [m["id"] for m in catalog["models"] if m["size_bytes"] < 500_000_000]
rt.installed()                            # what this machine holds
rt.remove("smollm-135m")                  # free the disk
print(rt.license_text("smollm-135m"))
```

`Runtime()` uses the catalog of Bit Lake Lab's apps
(`cav_runtime.DEFAULT_CATALOG`): models from Ollama and Hugging Face, converted on the
device. Models are cached in the user's cache folder (`cav_runtime.default_data_dir()`), or
in `Runtime(data_dir=...)`. Use your own models with `Runtime(source=...)`: a CAVS DB
repository, served or as a directory.

## Answers in JSON

Add `response_format` to a chat request to hold the answer to a JSON Schema:
`{"type": "json_schema", "json_schema": {"name": "person", "strict": true, "schema": {...}}}`,
or `{"type": "json_object"}` for any object. The answer is whole JSON unless `finish_reason` is
`length`.

## More

```python
rt.speak("phonon-40m-en", "Hello there", voice="Bryony")   # {"audio": {"data": <base64 WAV>}, "voices"}
rt.transcribe("parakeet-tdt-0.6b-v3", {"audio": {"data": wav_base64}, "timestamps": True})
rt.embed(model, ["first text", "second text"])            # an embedding model from your source
rt.decide("smollm-135m", {"state": "I was charged twice.", "questions": {   # no text: a probability per option
    "team": {"type": "choice", "criteria": ["billing", "shipping"]}}})
rt.device_info()                          # engines, CPU, GPUs, memory
cav_runtime.runtime_version()             # the runtime library's version
```

Errors raise `cav_runtime.CavRuntimeError`, with the runtime's `code`
(`MESH-E-NO-SPACE`, `MESH-E-NOT-FOUND`...); a stopped call raises `cav_runtime.CancelledError`.

One `Runtime` per data folder (the runtime locks it); share it between threads. With asyncio,
call it through `asyncio.to_thread`.

## Licence

The Python code is Apache-2.0. The runtime library inside the wheel is proprietary software of
Bit Lake Lab, distributed in binary form only ([LICENSE-BINARIES.md](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/LICENSE-BINARIES.md)). You may use them free of charge, commercially too, and ship them unmodified inside your applications, with the [third-party notices](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/THIRD-PARTY-NOTICES.txt). Each model has its
publisher's licence.

Source, issues and the SDKs for other languages: https://github.com/Bit-Lake-Lab/cav-runtime-sdks
