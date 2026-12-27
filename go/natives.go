package cavruntime

// Version is this SDK's version.
const Version = "0.3.0"

// RuntimeVersion is the version of the runtime library the SDK downloads when
// CAV_RUNTIME_LIBRARY does not name one.
const RuntimeVersion = "0.9.21"

// nativesURL is the release that holds the runtime library for each platform.
// The archives and their checksums are pinned in ../natives.json too; a test
// checks the two agree.
const nativesURL = "https://github.com/Bit-Lake-Lab/cav-runtime-sdks/releases/download/runtime-" + RuntimeVersion + "/"

type nativeArchive struct {
	platform string // the archive's platform name, as in natives.json
	archive  string // file name in the release
	sha256   string // of the archive
	lib      string // the library inside it
}

// natives maps GOOS/GOARCH to the archive that holds the runtime library.
var natives = map[string]nativeArchive{
	"darwin/arm64":  {"darwin-arm64", "cav-runtime-natives-0.9.21-darwin-arm64.tar.gz", "f74936c6c8670c5e4c731e934b3e4fa4a73dbe134f2455fe82354bd5a159f39e", "libmesh_ffi.dylib"},
	"linux/amd64":   {"linux-x64", "cav-runtime-natives-0.9.21-linux-x64.tar.gz", "911d9a34de2fc77ff54b9f6ca3acfdb874a028e448cd192d2ca731019868b530", "libmesh_ffi.so"},
	"linux/arm64":   {"linux-arm64", "cav-runtime-natives-0.9.21-linux-arm64.tar.gz", "1b48d337a8a189c36fb6a12d51014e3da6d0a4bb6c80512e2349170e4a538322", "libmesh_ffi.so"},
	"windows/amd64": {"win32-x64", "cav-runtime-natives-0.9.21-win32-x64.zip", "59c0687a27198cbdae5f3bafc42eb45d58ff45734d0e9c650c245ff482b49a7a", "mesh_ffi.dll"},
}
