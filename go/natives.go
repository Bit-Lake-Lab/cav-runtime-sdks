package cavruntime

// Version is this SDK's version.
const Version = "0.4.0"

// RuntimeVersion is the version of the runtime library the SDK downloads when
// CAV_RUNTIME_LIBRARY does not name one.
const RuntimeVersion = "0.11.0"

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
	"darwin/arm64":  {"darwin-arm64", "cav-runtime-natives-0.11.0-darwin-arm64.tar.gz", "7e3544a507b51ebecb9de8eadb7601b21ca4e890b3a14f3c881e25f7126da5cf", "libmesh_ffi.dylib"},
	"linux/amd64":   {"linux-x64", "cav-runtime-natives-0.11.0-linux-x64.tar.gz", "7af1468e3fc6abd883bba10b139a4646de8c89cdc7323e4f650d0154ce98a544", "libmesh_ffi.so"},
	"linux/arm64":   {"linux-arm64", "cav-runtime-natives-0.11.0-linux-arm64.tar.gz", "f079005005774dcc9dbc20aad1ebbfecea447497da7390c450c896045207a7d1", "libmesh_ffi.so"},
	"windows/amd64": {"win32-x64", "cav-runtime-natives-0.11.0-win32-x64.zip", "346f29805fd52d53f6ab781b60fead21179603a42692c89990a29c4a1d033f67", "mesh_ffi.dll"},
}
