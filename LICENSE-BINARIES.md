# CAV Runtime binaries

> **DRAFT — terms to be confirmed by Bit Lake Lab (legal review).** Nothing in this file is
> final. Until it is, ask Bit Lake Lab before you redistribute the binaries in any way not
> described below.

The source code in this repository is licensed under the Apache License 2.0 ([LICENSE](LICENSE)).
That licence does **not** cover the prebuilt CAV Runtime binaries:

| file | where it ships |
|---|---|
| `libmesh_ffi.dylib` (macOS arm64) | the `cav-runtime` wheel and npm package for macOS, the .NET package, the C/C++ archive for macOS |
| `libmesh_ffi.so` (Linux x86-64 and arm64) | the `cav-runtime` wheels and npm packages for Linux, the .NET package, the C/C++ archives for Linux |
| `mesh_ffi.dll`, `mesh_ffi.lib` (Windows x86-64) | the `cav-runtime` wheel and npm package for Windows, the .NET package, the C/C++ archive for Windows |
| `libmesh_ffi.a` (macOS arm64, iOS arm64, iOS simulator arm64) | `CavRuntimeFFI.xcframework`, which the Swift package uses |

Every one of them is also in the `runtime-<version>` releases of this repository, from which the
Go module and the Swift package download them.

The runtime is proprietary software of Bit Lake Lab. It is distributed in binary form only; its
source code is not published.

You may use the binaries, and redistribute them unmodified inside applications you build with
these SDKs (the `cav-runtime` packages on PyPI and npm, `BitLakeLab.Cav.Runtime` on NuGet, the
Swift package and the Go module in this repository, or the C/C++ archives attached to this
repository's GitHub Releases).

The C header `cavs_mesh.h` describes the runtime's interface so that these SDKs, and your own
code, can call it.

The full terms will be written after that review.
