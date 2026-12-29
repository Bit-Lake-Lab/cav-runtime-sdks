package cavruntime

import (
	"fmt"
	"sync"
	"sync/atomic"
	"unsafe"

	"github.com/ebitengine/purego"
)

// api holds the runtime's C functions (cavs_mesh.h). Every char * the runtime
// returns is freed with freeString.
type api struct {
	open           func(config string, err **byte) unsafe.Pointer
	close          func(mesh unsafe.Pointer)
	version        func() *byte
	freeString     func(s *byte)
	ensureProgress func(mesh unsafe.Pointer, model, options string, cb uintptr, user uintptr, err **byte) *byte
	chat           func(mesh unsafe.Pointer, model, request string, err **byte) *byte
	chatStream     func(mesh unsafe.Pointer, model, request string, cb uintptr, user uintptr, err **byte) *byte
	chatOrEscalate func(mesh unsafe.Pointer, local, remote, request string, threshold float32, err **byte) *byte
	catalog        func(mesh unsafe.Pointer, err **byte) *byte
	sourcesCatalog func(mesh unsafe.Pointer, err **byte) *byte
	license        func(mesh unsafe.Pointer, id string, err **byte) *byte
	readFile       func(mesh unsafe.Pointer, key string, err **byte) *byte
	installed      func(mesh unsafe.Pointer, err **byte) *byte
	remove         func(mesh unsafe.Pointer, model string, err **byte) *byte
	unload         func(mesh unsafe.Pointer, model string, err **byte) *byte
	embed          func(mesh unsafe.Pointer, model, request string, err **byte) *byte
	sessionReset   func(mesh unsafe.Pointer, session string, err **byte) *byte
	deviceInfo     func(mesh unsafe.Pointer, err **byte) *byte
	transcribe     func(mesh unsafe.Pointer, model, request string, err **byte) *byte
	speak          func(mesh unsafe.Pointer, model, request string, err **byte) *byte
	segment        func(mesh unsafe.Pointer, model, request string, err **byte) *byte
	decide         func(mesh unsafe.Pointer, model, request string, err **byte) *byte
	infer          func(mesh unsafe.Pointer, model, inputs string, err **byte) *byte
}

var (
	libMu   sync.Mutex
	libAPI  *api
	libPath string
	// callback is the one C callback (int (*)(const char *, void *user)) every
	// streaming and progress call passes; user is the id of the Go handler.
	callback uintptr
	handlers sync.Map // uintptr -> func(*byte) bool
	nextID   atomic.Uintptr
)

// loadLibrary loads the runtime library once per process. A later call with
// another path fails: a process holds one copy of the runtime.
func loadLibrary(path string) (*api, error) {
	libMu.Lock()
	defer libMu.Unlock()
	if libAPI != nil {
		if path != "" && path != libPath {
			return nil, fmt.Errorf("cav-runtime: the runtime library is already loaded from %s", libPath)
		}
		return libAPI, nil
	}
	if path == "" {
		p, err := LibraryPath()
		if err != nil {
			return nil, err
		}
		path = p
	}
	h, err := openLibrary(path)
	if err != nil {
		return nil, fmt.Errorf("cav-runtime: loading %s: %w", path, err)
	}
	a := &api{}
	if err := bind(a, h); err != nil {
		return nil, fmt.Errorf("cav-runtime: %s: %w", path, err)
	}
	callback = purego.NewCallback(dispatch)
	libAPI, libPath = a, path
	return a, nil
}

func bind(a *api, h uintptr) (err error) {
	defer func() {
		if r := recover(); r != nil {
			err = fmt.Errorf("%v", r)
		}
	}()
	reg := func(fn any, name string) { purego.RegisterLibFunc(fn, h, name) }
	reg(&a.open, "cavs_mesh_open")
	reg(&a.close, "cavs_mesh_close")
	reg(&a.version, "cavs_mesh_version")
	reg(&a.freeString, "cavs_mesh_free_string")
	reg(&a.ensureProgress, "cavs_mesh_ensure_progress")
	reg(&a.chat, "cavs_mesh_chat")
	reg(&a.chatStream, "cavs_mesh_chat_stream")
	bindChatOrEscalate(a, h)
	reg(&a.catalog, "cavs_mesh_catalog")
	reg(&a.sourcesCatalog, "cavs_mesh_sources_catalog")
	reg(&a.license, "cavs_mesh_license")
	reg(&a.readFile, "cavs_mesh_read_file")
	reg(&a.installed, "cavs_mesh_installed")
	reg(&a.remove, "cavs_mesh_remove")
	reg(&a.unload, "cavs_mesh_unload")
	reg(&a.embed, "cavs_mesh_embed")
	reg(&a.sessionReset, "cavs_mesh_session_reset")
	reg(&a.deviceInfo, "cavs_mesh_device_info")
	reg(&a.transcribe, "cavs_mesh_transcribe")
	reg(&a.speak, "cavs_mesh_speak")
	reg(&a.segment, "cavs_mesh_segment")
	reg(&a.decide, "cavs_mesh_decide")
	reg(&a.infer, "cavs_mesh_infer")
	return nil
}

// dispatch is the C callback: it hands the text to the handler registered
// under user, and returns 0 (stop) when the handler says so.
//
// C declares the result as int; it is returned as a uintptr because Windows
// callbacks must return exactly one uintptr-sized value. C reads the int from
// the low half of the same register, on x86-64 and arm64 alike.
func dispatch(text *byte, user uintptr) uintptr {
	h, ok := handlers.Load(user)
	if !ok {
		return 1
	}
	if h.(func(*byte) bool)(text) {
		return 1
	}
	return 0
}

// register makes fn reachable from the C callback; the returned id is the
// call's user pointer. Call the returned func once the call has returned.
func register(fn func(*byte) bool) (uintptr, func()) {
	id := nextID.Add(1)
	handlers.Store(id, fn)
	return id, func() { handlers.Delete(id) }
}

// cBytes copies a NUL-terminated C string.
func cBytes(p *byte) []byte {
	if p == nil {
		return nil
	}
	n := 0
	for *(*byte)(unsafe.Add(unsafe.Pointer(p), n)) != 0 {
		n++
	}
	return append([]byte(nil), unsafe.Slice(p, n)...)
}

// take copies a string the runtime returned and frees it.
func (a *api) take(p *byte) []byte {
	if p == nil {
		return nil
	}
	b := cBytes(p)
	a.freeString(p)
	return b
}

// RuntimeLibraryVersion returns the version of the runtime library, loading
// it (and downloading it, the first time) if no Runtime has.
func RuntimeLibraryVersion() (string, error) {
	a, err := loadLibrary("")
	if err != nil {
		return "", err
	}
	return string(cBytes(a.version())), nil
}
