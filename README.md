# CAV Runtime SDKs

Run AI models on the user's own machine, from Python, Node.js, C or C++. The CAV Runtime
downloads a model, checks it, converts it on the device and runs it on the CPU or the GPU:
chat (streaming, tools, reasoning), embeddings, speech to text, text to speech and image
segmentation. Nothing is sent to a server to compute an answer.

| Language | Package | Install |
|---|---|---|
| Python 3.9+ | [`cav-runtime`](python/) on PyPI | `pip install cav-runtime` |
| Node.js 20+ | [`@bitlakelab/cav-runtime`](node/) on npm | `npm install @bitlakelab/cav-runtime` |
| C, C++17 | [`cav-runtime-c-<version>-<platform>`](c/) archives on the [releases](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/releases) | download, then `find_package(cav-runtime)` |
| Kotlin Multiplatform (Android, iOS, desktop JVM) | `com.bitlakelab:cav-runtime` on Maven Central | see [cavs-kmp](https://github.com/Bit-Lake-Lab/cavs-kmp) |

Platforms: **macOS arm64** (13 or later), **Linux x86-64** (glibc 2.28 or later) and
**Windows x86-64**.

## Quick start

Python:

```python
import cav_runtime

with cav_runtime.Runtime() as rt:
    rt.ensure("smollm-135m")                       # downloads and converts it the first time
    for piece in rt.chat_stream("smollm-135m", [{"role": "user", "content": "Hello!"}]):
        print(piece, end="", flush=True)
```

Node.js:

```ts
import { Runtime } from "@bitlakelab/cav-runtime";

const rt = Runtime.open();
await rt.ensure("smollm-135m");
for await (const piece of rt.chatStream("smollm-135m", [{ role: "user", content: "Hello!" }])) {
  process.stdout.write(piece);
}
await rt.close();
```

C++:

```cpp
#include "cav_runtime.hpp"

cav::Runtime rt(R"({"data_dir": "/tmp/cav", "source": "/tmp/cav/source",
                    "catalog": "https://cavchat-api.bitlakelab.com/v1/models/catalog"})");
rt.ensure("smollm-135m");
rt.chat_stream("smollm-135m", R"({"messages": [{"role": "user", "content": "Hello!"}]})",
               [](std::string_view piece) { std::cout << piece; return true; });
```

## Where models come from

By default the SDKs use the **catalog** of Bit Lake Lab's apps
(`https://cavchat-api.bitlakelab.com/v1/models/catalog`, signed). It lists hundreds of models
by id (`smollm-135m`, `gemma-3-1b-it`, `qwen3-4b`...). For each one, the runtime downloads the
weights from their publisher (Ollama or Hugging Face), checks them against the catalog, converts
them on the device and keeps them in a local cache. `sources_catalog()` / `sourcesCatalog()`
lists them, with what each one can do, its size and its licence.

A model's licence is its publisher's: read it (`license_text` / `licenseText`) before you
ship an app that uses it.

You can also point the runtime at your own models: a CAVS DB repository, served or as a
directory (the `source` option).

## Things to know

- **One runtime per data folder.** The runtime locks its data folder; open it once per process
  and share it. Calls can run from several threads (Python) or at once (Node.js).
- **The first `ensure` downloads.** Later ones load from the cache, offline too.
- **Errors carry a code**: `MESH-E-NO-SPACE`, `MESH-E-SOURCE-UNREACHABLE`,
  `MESH-E-NOT-FOUND`, `MESH-E-CANCELLED`...
- The runtime version these packages ship is in [natives.json](natives.json)
  (`runtime_version()` / `runtimeVersion()` at run time).

## Licences

The SDKs' code (Python, TypeScript, C and C++) is under the [Apache License 2.0](LICENSE).
The runtime library they ship is proprietary software of Bit Lake Lab, distributed in binary
form only: see [LICENSE-BINARIES.md](LICENSE-BINARIES.md).

## Building from this repository

```sh
python3 scripts/fetch-natives.py            # the runtime libraries, checked against natives.json
cd python && python scripts/build_wheels.py # wheels in python/dist
cd node && npm ci && npm run build && node scripts/prepare-npm.mjs
python3 scripts/package-c.py                # C/C++ archives in dist/ (Windows needs llvm-dlltool)
```

Tests: `python -m pytest` in `python/` (with a wheel installed) and `npm test` in `node/`
(with the library in `node/native/`). Set `CAV_RUNTIME_TEST_MODEL=smollm-135m` to run the ones
that download a model.

Security reports: see [SECURITY.md](SECURITY.md).
