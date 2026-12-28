# CAV Runtime for C and C++

AI models on the user's own machine, from C or C++17. Each archive on the
[releases](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/releases) holds, for one platform:

| | |
|---|---|
| `include/cavs_mesh.h` | the C API: every argument and result is UTF-8 JSON |
| `include/cav_runtime.hpp` | a header-only C++17 wrapper (`cav::Runtime`, `cav::Error`) |
| `lib/` (and `bin/` on Windows) | the runtime library; `mesh_ffi.lib` to link with MSVC |
| `lib/cmake/cav-runtime/` | `find_package(cav-runtime)` gives the target `cav::runtime` |
| `examples/` | `chat.c` and `chat.cpp`, with their CMakeLists.txt |

Platforms: `darwin-arm64` (macOS 13+), `linux-x64` and `linux-arm64` (glibc 2.28+), `win32-x64`.

## CMake

```cmake
find_package(cav-runtime REQUIRED)          # -DCMAKE_PREFIX_PATH=<unpacked archive>
target_link_libraries(my_app PRIVATE cav::runtime)
```

Ship the library beside your program (Windows: `mesh_ffi.dll` next to the .exe; macOS and
Linux: in a folder your program's rpath names).

## C

```c
#include <stdio.h>
#include "cavs_mesh.h"

char *err = NULL;
CavsMesh *mesh = cavs_mesh_open(
    "{\"data_dir\": \"/tmp/cav\", \"source\": \"/tmp/cav/source\","
    " \"catalog\": \"https://cavchat-api.bitlakelab.com/v1/models/catalog\"}", &err);
char *ready = cavs_mesh_ensure_progress(mesh, "smollm-135m", "{}", NULL, NULL, &err);
cavs_mesh_free_string(ready);
char *reply = cavs_mesh_chat(mesh, "smollm-135m",
    "{\"messages\": [{\"role\": \"user\", \"content\": \"Hello!\"}]}", &err);
/* ... */
cavs_mesh_free_string(reply);
cavs_mesh_close(mesh);
```

A function that fails returns NULL and stores a JSON error in `*err`
(`{"error": {"message", "code": "MESH-E-..."}}`). Free every returned string, results and
errors alike, with `cavs_mesh_free_string`. Callbacks (`cavs_mesh_chat_stream`,
`cavs_mesh_ensure_progress`) run on the calling thread; return 0 from them to stop.

With only a catalog, `source` may name an empty folder (or one that does not exist yet):
models then come from the catalog. The header documents every function.

## C++

```cpp
#include "cav_runtime.hpp"
#include <iostream>

cav::Runtime rt(R"({"data_dir": "/tmp/cav", "source": "/tmp/cav/source",
                    "catalog": "https://cavchat-api.bitlakelab.com/v1/models/catalog"})");
rt.ensure("smollm-135m", "{}", [](std::string_view event) { return true; });
std::string reply = rt.chat_stream(
    "smollm-135m", R"({"messages": [{"role": "user", "content": "Hello!"}]})",
    [](std::string_view piece) { std::cout << piece; return true; });
```

Errors throw `cav::Error` (`code()`, `what()`, `json()`). Requests and results are JSON
strings: use the JSON library you already have.

## Licence

The headers' wrapper, the CMake files and the examples are Apache-2.0. The runtime library is
proprietary software of Bit Lake Lab, distributed in binary form only ([LICENSE-BINARIES.md](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/LICENSE-BINARIES.md)). You may use them free of charge, commercially too, and ship them unmodified inside your applications, with the [third-party notices](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/THIRD-PARTY-NOTICES.txt).
Each model has its publisher's licence.
