package cavruntime

// Version is this SDK's version.
const Version = "0.6.0"

// RuntimeVersion is the version of the runtime library the SDK downloads when
// CAV_RUNTIME_LIBRARY does not name one.
const RuntimeVersion = "0.13.0"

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
	"darwin/arm64":  {"darwin-arm64", "cav-runtime-natives-0.13.0-darwin-arm64.tar.gz", "775caf86cadb9f2df309b04fc8b3ff6f6b10124bfd16c7b78bbd749f34906eff", "libmesh_ffi.dylib"},
	"linux/amd64":   {"linux-x64", "cav-runtime-natives-0.13.0-linux-x64.tar.gz", "bf2d1d6341b9332440c17f024746168c6ef03fb75fbbe07925da0541b29bd4bc", "libmesh_ffi.so"},
	"linux/arm64":   {"linux-arm64", "cav-runtime-natives-0.13.0-linux-arm64.tar.gz", "e34c93c6616d8921693b8260b9c9358191064b524ab7112125101b267bd0e175", "libmesh_ffi.so"},
	"windows/amd64": {"win32-x64", "cav-runtime-natives-0.13.0-win32-x64.zip", "8e129d14311dbb3b139e27e06aafff3403fe5173d16e0ed58cead0226c1adda3", "mesh_ffi.dll"},
}
