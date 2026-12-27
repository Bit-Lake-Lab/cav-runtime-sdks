# Changelog

Every package in this repository (`cav-runtime` on PyPI, `@bitlakelab/cav-runtime` on npm,
the C/C++ archives) shares one version.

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
