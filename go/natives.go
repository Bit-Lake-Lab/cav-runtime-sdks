package cavruntime

// Version is this SDK's version.
const Version = "0.5.0"

// RuntimeVersion is the version of the runtime library the SDK downloads when
// CAV_RUNTIME_LIBRARY does not name one.
const RuntimeVersion = "0.12.0"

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
	"darwin/arm64":  {"darwin-arm64", "cav-runtime-natives-0.12.0-darwin-arm64.tar.gz", "1b23e49c032b7a183cd88d7514b94838cd2ea5d90f7eb5a6c6519116e329279e", "libmesh_ffi.dylib"},
	"linux/amd64":   {"linux-x64", "cav-runtime-natives-0.12.0-linux-x64.tar.gz", "19c5c79829d0be48866790b76e590898f0e78237c14e4c9a04ab47555e108248", "libmesh_ffi.so"},
	"linux/arm64":   {"linux-arm64", "cav-runtime-natives-0.12.0-linux-arm64.tar.gz", "3b356bdfbc9cb15ded67effa55d2df0c53639adafebb9589bb2d9339855bd645", "libmesh_ffi.so"},
	"windows/amd64": {"win32-x64", "cav-runtime-natives-0.12.0-win32-x64.zip", "4af554eb5ecb9a894b461df1d04ef23af063e384b2184b5e9fbc2dbff8e69754", "mesh_ffi.dll"},
}
