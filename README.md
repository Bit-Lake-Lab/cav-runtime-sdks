# CAV Runtime SDKs

Run AI models on the user's own machine, from Python, Node.js, Swift, Go, .NET, C or C++. The CAV Runtime
downloads a model, checks it, converts it on the device and runs it on the CPU or the GPU:
chat (streaming, tools, reasoning), embeddings, speech to text, text to speech and image
segmentation. Nothing is sent to a server to compute an answer.

| Language | Package | Install |
|---|---|---|
| Python 3.9+ | [`cav-runtime`](python/) on PyPI | `pip install cav-runtime` |
| Node.js 20+ | [`@bitlakelab/cav-runtime`](node/) on npm | `npm install @bitlakelab/cav-runtime` |
| Swift 5.9+ (macOS 13+, iOS 15+) | [`CavRuntime`](swift/), a Swift package | `.package(url: "https://github.com/Bit-Lake-Lab/cav-runtime-sdks", from: "0.6.0")` |
| Go 1.25+ | [`github.com/Bit-Lake-Lab/cav-runtime-sdks/go`](go/) | `go get github.com/Bit-Lake-Lab/cav-runtime-sdks/go` |
| .NET 8+ | [`BitLakeLab.Cav.Runtime`](dotnet/) on NuGet | `dotnet add package BitLakeLab.Cav.Runtime` |
| C, C++17 | [`cav-runtime-c-<version>-<platform>`](c/) archives on the [releases](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/releases) | download, then `find_package(cav-runtime)` |
| Kotlin Multiplatform (Android, iOS, desktop JVM) | `com.bitlakelab:cav-runtime` on Maven Central | see [cavs-kmp](https://github.com/Bit-Lake-Lab/cavs-kmp) |

Platforms:
- **macOS arm64** (13 or later);
- **Linux x86-64** and **Linux arm64** (glibc 2.28 or later: Raspberry Pi 5, Graviton, Ampere...);
- **Windows x86-64**;
- for Swift, **iOS** 15 or later on devices and on the simulator (arm64).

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

Save the Node.js examples as `.mjs` (an ES module, so top-level `await` works) or set
`"type": "module"` in package.json; `require("@bitlakelab/cav-runtime")` also works from CommonJS.

Swift:

```swift
import CavRuntime

let rt = try Runtime()
try await rt.ensure("smollm-135m")
for try await piece in rt.chatStream("smollm-135m", messages: [["role": "user", "content": "Hello!"]]) {
    print(piece, terminator: "")
}
```

Go:

```go
ctx := context.Background() // imports and the full program: go/README.md
rt, err := cavruntime.Open(cavruntime.Options{})
if err != nil { log.Fatal(err) }
defer rt.Close()
if _, err := rt.Ensure(ctx, "smollm-135m", nil); err != nil { log.Fatal(err) }
req := cavruntime.ChatRequest(cavruntime.Message{"role": "user", "content": "Hello!"})
_, err = rt.ChatStream(ctx, "smollm-135m", req, func(piece string) bool { fmt.Print(piece); return true })
```

C#:

```csharp
using BitLakeLab.Cav.Runtime;

using var rt = new CavRuntime();
await rt.EnsureAsync("smollm-135m");
await foreach (var piece in rt.ChatStreamAsync("smollm-135m",
    CavRuntime.ChatRequest(CavRuntime.Message("user", "Hello!"))))
    Console.Write(piece);
```

C++:

```cpp
#include "cav_runtime.hpp"
#include <iostream>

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
lists them, with what each one can do, its size and its licence. The catalog holds chat, vision,
speech-to-text and text-to-speech models; for embeddings and image segmentation, use models from
your own `source`.

A model's licence is its publisher's: read it (`license_text` / `licenseText`) before you
ship an app that uses it.

You can also point the runtime at your own models: a CAVS DB repository, served or as a
directory (the `source` option).

## Things to know

- **One runtime per data folder.** The runtime locks its data folder; open it once per process
  and share it. Calls can run from several threads at once, in every language.
  Those to the same model are answered at the same time, up to sixteen of them; each takes memory
  for its own conversation.
- **The first `ensure` downloads.** Later ones load from the cache, offline too.
- **Errors carry a code**: `MESH-E-NO-SPACE`, `MESH-E-SOURCE-UNREACHABLE`,
  `MESH-E-NOT-FOUND`, `MESH-E-CANCELLED`...
- The runtime version these packages ship is in [natives.json](natives.json)
  (`runtime_version()` / `runtimeVersion()` at run time).
- **How each SDK gets the runtime library.**
  - Python, Node.js, .NET and C/C++ carry it in their packages.
  - The Go module downloads it from the `runtime-<version>` release the first time, checks its
    SHA-256 and caches it; set `CAV_RUNTIME_NO_DOWNLOAD=1` to forbid that.
  - SwiftPM downloads the XCFramework and checks its checksum.
  - In every language, `CAV_RUNTIME_LIBRARY` loads another copy instead.

## Licences

The SDKs' code (Python, TypeScript, Swift, Go, C#, C and C++) is under the
[Apache License 2.0](LICENSE).
The runtime library they ship is proprietary software of Bit Lake Lab, distributed in binary
form only: see [LICENSE-BINARIES.md](LICENSE-BINARIES.md).
You may use them free of charge, commercially too, and ship them unmodified inside your applications, with the [third-party notices](THIRD-PARTY-NOTICES.txt).

## Building from this repository

```sh
python3 scripts/fetch-natives.py            # the runtime libraries, checked against natives.json
(cd python && python scripts/build_wheels.py)              # wheels in python/dist
(cd node && npm ci && npm run build && node scripts/prepare-npm.mjs)
python3 scripts/package-c.py                # C/C++ archives in dist/ (Windows needs llvm-dlltool)
dotnet pack dotnet/src/BitLakeLab.Cav.Runtime -c Release -o dist/nuget
```

Tests:

| SDK | Command | Needs |
|---|---|---|
| Python | `python -m pytest` in `python/` | a wheel installed |
| Node.js | `npm test` in `node/` | the library in `node/native/` |
| Swift | `swift test` | nothing (SwiftPM downloads the XCFramework) |
| Go | `go test ./...` in `go/` | nothing (it downloads the library) |
| .NET | `dotnet test --project tests/BitLakeLab.Cav.Runtime.Tests` in `dotnet/` | `CAV_RUNTIME_LIBRARY` |

Set `CAV_RUNTIME_TEST_MODEL=smollm-135m` to run the tests that download a model.

### A new runtime

The runtime library comes from the CAV Runtime's own build (the one cavs-kmp ships). To move
to a new runtime version:

1. `scripts/make-runtime-release.py` turns that build's outputs into the per-platform archives
   and the XCFramework, with SHA256SUMS.
2. Publish them as the `runtime-<version>` release.
3. Update the pins:
   - `natives.json`;
   - `go/natives.go`;
   - `runtimeVersion` and `ffiChecksum` in `Package.swift`.

   `scripts/check-versions.py` fails while any pin disagrees.

Changes: [CHANGELOG.md](CHANGELOG.md).

Security reports: see [SECURITY.md](SECURITY.md).
