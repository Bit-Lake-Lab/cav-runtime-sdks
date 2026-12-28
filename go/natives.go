package cavruntime

// Version is this SDK's version.
const Version = "0.3.1"

// RuntimeVersion is the version of the runtime library the SDK downloads when
// CAV_RUNTIME_LIBRARY does not name one.
const RuntimeVersion = "0.9.22"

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
	"darwin/arm64":  {"darwin-arm64", "cav-runtime-natives-0.9.22-darwin-arm64.tar.gz", "d25f01ca1344525e9169d242f1a35c82532cac1842e9ae9da685b018716d6dc8", "libmesh_ffi.dylib"},
	"linux/amd64":   {"linux-x64", "cav-runtime-natives-0.9.22-linux-x64.tar.gz", "cd8a538146eab2af50c09e7a2f5bd17c72a93d35b53c104b3d8dc19aeae62f7c", "libmesh_ffi.so"},
	"linux/arm64":   {"linux-arm64", "cav-runtime-natives-0.9.22-linux-arm64.tar.gz", "751ccc67ceea9168dd8606583db74f2990ccdad2d36d8a11ccce2c50d28b6174", "libmesh_ffi.so"},
	"windows/amd64": {"win32-x64", "cav-runtime-natives-0.9.22-win32-x64.zip", "418e277f10f58f442bde855eeaeacb04d1918be623afc282bf6fb351722d94fa", "mesh_ffi.dll"},
}
