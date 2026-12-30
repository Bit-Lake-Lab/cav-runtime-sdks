# Changelog

Every package in this repository shares one version: `cav-runtime` on PyPI,
`@bitlakelab/cav-runtime` on npm, `BitLakeLab.Cav.Runtime` on NuGet, the Swift package, the Go
module (`go/v<version>`) and the C/C++ archives.

## [0.6.0] - 2026-12-30

The runtime is 0.13.0 (`c7aa4f3`), from 0.12.0. No API change.

### Added

- A small model of the same family can guess a large one's words ahead, for one answer at a
  time: `engine_args` `{"draft_model": "<its name>"}`. The answers do not change. It is
  for large models (27B with a 0.8B); a mixture of experts gains nothing.
- Conversations kept on disk after a model is unloaded, and read back instead of computed:
  `engine_args` `{"saved_sessions": "<folder>"}`. Off unless asked: the files hold what was said.
- On Apple GPUs, a conversation in about half the memory: `engine_args` `{"cache": "bytes"}`.

### Changed

- Several answers at once on an Apple GPU come about twice as fast in all, and up to sixteen
  calls share the work instead of eight. One call alone is as it was.
- Converting a model to Q2_K to Q6_K on the device takes half the time or less.
- Models made of many small parts download several times as fast from a static host.

### Fixed

- A data folder closed and opened again at once could be refused as in use by another process.

## [0.5.0] - 2026-12-29

The runtime is 0.12.0 (`2490647`), from 0.11.0. No API change.

### Changed

- Calls to one model from several threads are answered at the same time: their next words are
  computed together, for up to eight calls. Before, the second waited for the first to end.
  Together they usually finish sooner (little or not at all on a small GPU); each one is slower than
  alone, and each keeps its own conversation in memory. Some models (such as Qwen 3.5, LFM2 and
  Gemma 3n) take turns word by word instead: they start sooner and finish in the same time.
- A long prompt no longer stops the answers already under way: it is read between them.

### Fixed

- `ensure` called again right after a failed download starts over. It could return the earlier
  error.

## [0.4.0] - 2026-12-28

The runtime is 0.11.0 (`c316309`), from 0.9.22.

### Added

- `decide` in every language (`Decide` in Go, `DecideAsync` in .NET): typed decisions, a
  probability for every option and no text generated, on decision models and chat models.
- Chat answers held to JSON: `response_format` in the request, `{"type": "json_object"}` or
  `{"type": "json_schema", "json_schema": {"name", "schema", "strict"}}`. The answer is whole
  JSON unless `max_tokens` or the context ends first (`finish_reason` `length`). With `strict`, a
  schema with a keyword that cannot be held (`pattern`, `uniqueItems`...) is refused.
- Functions with `"strict": true`: a call's arguments fit the function's `parameters`, on the
  models that write their calls as JSON after a marker (Qwen, Hermes, Mistral). On the others it
  changes nothing.

### Fixed

- Removing or updating a model gives back all of its disk space. A copy of the model's file was
  left behind.

## [0.3.2] - 2026-12-28

The terms of the runtime binaries are final. No code change: the runtime is still 0.9.22.

### Changed

- [LICENSE-BINARIES.md](LICENSE-BINARIES.md) is no longer a draft. You may use the binaries free of
  charge, commercially too, and ship them unmodified inside your applications.
- The terms also apply to the earlier versions that carry the draft, and to the `runtime-0.9.22`
  archives that the Go module and the Swift package download.

### Added

- `THIRD-PARTY-NOTICES.txt`: the third-party software inside the binaries and its licences. The
  wheels, the npm packages, the NuGet package and the C/C++ archives carry it. Include it, or its
  text, with your application.

## [0.3.1] - 2026-12-28

The runtime is 0.9.22 (`9af52bf`). No API change in any language.

### Changed

- The runtime's model store (CAVS DB) goes from 0.18 to 0.22, and with it the CAVS crates to
  2.3.0. Models already in a data folder are read as they are.

## [0.3.0] - 2026-12-27

Swift, Go and .NET SDKs, and Linux arm64 for every language. The runtime is the same: 0.9.21
(`9db8843`).

### Added

- Swift: a Swift package (`CavRuntime`) for macOS 13+ and iOS 15+ (device and simulator).
  - Async/await throughout. `chatStream` is an `AsyncThrowingStream`, and cancelling the task
    stops the model.
  - The runtime comes as an XCFramework of static libraries, downloaded by SwiftPM and checked
    against its checksum.
- Go: `github.com/Bit-Lake-Lab/cav-runtime-sdks/go`, with no cgo.
  - The first run downloads the library for the platform (macOS arm64, Linux x86-64 and arm64,
    Windows x86-64), checks its SHA-256 and caches it.
  - `context.Context` stops a call. `CAV_RUNTIME_LIBRARY` points at a library of your own.
- .NET: `BitLakeLab.Cav.Runtime` for .NET 8 and later.
  - Tasks and `IAsyncEnumerable` streaming; a `CancellationToken` stops the model.
  - The package carries the library of each platform under `runtimes/<rid>/native`, so the
    .NET host finds it with no setup.
- Linux arm64 (glibc 2.28+, such as Raspberry Pi 5, Graviton or Ampere) for every language:
  - a `manylinux_2_28_aarch64` wheel;
  - `@bitlakelab/cav-runtime-linux-arm64`;
  - a C/C++ archive;
  - in the Go module and the NuGet package.
- `runtime-<version>` releases hold the runtime library of each platform, with its header and
  licence. The Go module and the Swift package download from them, and the other packages are
  built from them; `natives.json` pins every file by SHA-256.

## [0.2.0] - 2026-12-27

The first release of the CAV Runtime SDKs for Python, Node.js, C and C++, with runtime
0.9.21 (`9db8843`), the one cavs-kmp 0.1.30 ships. The version follows the Kotlin SDK's,
which becomes `com.bitlakelab:cav-runtime` 0.2.0.

### Added

- Python: `cav-runtime` on PyPI. Wheels for macOS arm64, Linux x86-64 (manylinux 2.28) and
  Windows x86-64, Python 3.9 or later.
  - `Runtime` covers the whole runtime API: `ensure` with progress, `chat`, `chat_stream`
    (an iterator), `embed`, `transcribe`, `speak`, `segment`, `infer`, the catalogs,
    `installed`, `remove`, `device_info`.
  - Callbacks can stop a call; calls can come from several threads.
- Node.js: `@bitlakelab/cav-runtime` on npm, with the library for each platform in
  `@bitlakelab/cav-runtime-<platform>`.
  - The same API with Promises. Calls run on a worker thread, so the event loop keeps
    running.
  - `chatStream` is an async iterator; `AbortSignal` stops a call.
- C and C++: an archive per platform on the GitHub release. It holds `cavs_mesh.h`, a
  header-only C++17 wrapper (`cav_runtime.hpp`), the library, the import library for MSVC,
  a CMake package (`cav::runtime`) and examples.
- By default, models come from the catalog of Bit Lake Lab's apps. The runtime downloads them
  from Ollama or Hugging Face and converts them on the device. The SDKs need no model
  source of their own.
- CI builds every package once and tests those packages on Linux, macOS and Windows with a
  real model (`smollm-135m`).
