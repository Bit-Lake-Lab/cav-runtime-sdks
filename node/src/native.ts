// Loads the runtime's shared library and declares its C functions (cavs_mesh.h).
import koffi from "koffi";
import * as fs from "node:fs";
import * as path from "node:path";

export const LIBRARY_ENV = "CAV_RUNTIME_LIBRARY";

export function libraryFileName(): string {
  switch (process.platform) {
    case "darwin":
      return "libmesh_ffi.dylib";
    case "win32":
      return "mesh_ffi.dll";
    default:
      return "libmesh_ffi.so";
  }
}

/** The npm platform name this machine needs, such as `darwin-arm64`. */
export function platformName(): string {
  return `${process.platform}-${process.arch}`;
}

/** The library this package loads: $CAV_RUNTIME_LIBRARY, else the platform package's. */
export function libraryPath(): string {
  const override = process.env[LIBRARY_ENV];
  if (override) {
    return override;
  }
  const name = libraryFileName();
  const candidates = [path.join(__dirname, "..", "..", "native", name)];
  try {
    const pkg = `@bitlakelab/cav-runtime-${platformName()}`;
    candidates.push(path.join(path.dirname(require.resolve(`${pkg}/package.json`)), name));
  } catch {
    // not installed: no runtime for this platform
  }
  return candidates.find((c) => fs.existsSync(c)) ?? candidates[candidates.length - 1];
}

// Calls run on koffi's own stacks, 128 KiB by default for async calls: loading a model needs
// more. 16 MiB is koffi's maximum; it is reserved, not used, until a call needs it.
const STACK = 16 * 1024 * 1024;
try {
  koffi.config({ ...koffi.config(), sync_stack_size: STACK, async_stack_size: STACK });
} catch {
  // Another package configured koffi first; asyncSafe tells the runtime what that allows.
}

/**
 * Whether calls may run on koffi's worker threads. When koffi's async stack is too small
 * (another package configured it before this one loaded), calls run on the main thread.
 */
export const asyncSafe = (koffi.config().async_stack_size ?? 0) >= 8 * 1024 * 1024;

const OnText = koffi.proto("int cav_on_text(const char *text, void *user)");
const OnEvent = koffi.proto("int cav_on_event(const char *json, void *user)");

function declare(lib: ReturnType<typeof koffi.load>) {
  return {
    open: lib.func("void *cavs_mesh_open(const char *config, _Out_ void **err)"),
    close: lib.func("void cavs_mesh_close(void *mesh)"),
    freeString: lib.func("void cavs_mesh_free_string(void *s)"),
    version: lib.func("const char *cavs_mesh_version()"),
    ensureProgress: lib.func(
      "void *cavs_mesh_ensure_progress(void *mesh, const char *model, const char *options, cav_on_event *on_event, void *user, _Out_ void **err)",
    ),
    infer: lib.func("void *cavs_mesh_infer(void *mesh, const char *model, const char *inputs, _Out_ void **err)"),
    chat: lib.func("void *cavs_mesh_chat(void *mesh, const char *model, const char *request, _Out_ void **err)"),
    chatStream: lib.func(
      "void *cavs_mesh_chat_stream(void *mesh, const char *model, const char *request, cav_on_text *on_text, void *user, _Out_ void **err)",
    ),
    chatOrEscalate: lib.func(
      "void *cavs_mesh_chat_or_escalate(void *mesh, const char *local, const char *remote, const char *request, float threshold, _Out_ void **err)",
    ),
    catalog: lib.func("void *cavs_mesh_catalog(void *mesh, _Out_ void **err)"),
    sourcesCatalog: lib.func("void *cavs_mesh_sources_catalog(void *mesh, _Out_ void **err)"),
    license: lib.func("void *cavs_mesh_license(void *mesh, const char *id, _Out_ void **err)"),
    readFile: lib.func("void *cavs_mesh_read_file(void *mesh, const char *key, _Out_ void **err)"),
    installed: lib.func("void *cavs_mesh_installed(void *mesh, _Out_ void **err)"),
    remove: lib.func("void *cavs_mesh_remove(void *mesh, const char *model, _Out_ void **err)"),
    unload: lib.func("void *cavs_mesh_unload(void *mesh, const char *model, _Out_ void **err)"),
    embed: lib.func("void *cavs_mesh_embed(void *mesh, const char *model, const char *request, _Out_ void **err)"),
    sessionReset: lib.func("void *cavs_mesh_session_reset(void *mesh, const char *session, _Out_ void **err)"),
    deviceInfo: lib.func("void *cavs_mesh_device_info(void *mesh, _Out_ void **err)"),
    transcribe: lib.func(
      "void *cavs_mesh_transcribe(void *mesh, const char *model, const char *request, _Out_ void **err)",
    ),
    speak: lib.func("void *cavs_mesh_speak(void *mesh, const char *model, const char *request, _Out_ void **err)"),
    segment: lib.func("void *cavs_mesh_segment(void *mesh, const char *model, const char *request, _Out_ void **err)"),
    decide: lib.func("void *cavs_mesh_decide(void *mesh, const char *model, const char *request, _Out_ void **err)"),
  };
}

type Functions = ReturnType<typeof declare>;
let loaded: Functions | undefined;

/** The runtime's functions, loading the library on first use. */
export function fns(): Functions {
  if (!loaded) {
    const file = libraryPath();
    if (!fs.existsSync(file)) {
      throw new Error(
        `cav-runtime: no runtime library for ${platformName()} (looked for ${file}). ` +
          `Install @bitlakelab/cav-runtime-${platformName()} if it exists, or set ${LIBRARY_ENV} ` +
          `to the path of ${libraryFileName()}.`,
      );
    }
    loaded = declare(koffi.load(file));
  }
  return loaded;
}

/** Copy a string the runtime returned and free it. */
export function takeString(ptr: unknown): string | null {
  if (!ptr) {
    return null;
  }
  try {
    return koffi.decode(ptr, "char", -1) as string;
  } finally {
    fns().freeString(ptr);
  }
}

export type Callback = ReturnType<typeof koffi.register>;

export function registerOnText(fn: (text: string) => number): Callback {
  return koffi.register((text: string) => fn(text), koffi.pointer(OnText));
}

export function registerOnEvent(fn: (json: string) => number): Callback {
  return koffi.register((json: string) => fn(json), koffi.pointer(OnEvent));
}

export function unregister(cb: Callback): void {
  koffi.unregister(cb);
}
