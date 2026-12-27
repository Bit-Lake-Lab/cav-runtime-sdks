//go:build windows

package cavruntime

import (
	"math"
	"syscall"
	"unsafe"

	"github.com/ebitengine/purego"
)

func openLibrary(path string) (uintptr, error) {
	h, err := syscall.LoadLibrary(path)
	return uintptr(h), err
}

// On Windows purego passes every argument as an integer. The threshold is the
// fifth argument, which the x64 calling convention puts on the stack whatever
// its type, so its bits go there as an integer.
func bindChatOrEscalate(a *api, h uintptr) {
	var fn func(mesh unsafe.Pointer, local, remote, request string, threshold uintptr, err **byte) *byte
	purego.RegisterLibFunc(&fn, h, "cavs_mesh_chat_or_escalate")
	a.chatOrEscalate = func(mesh unsafe.Pointer, local, remote, request string, threshold float32, err **byte) *byte {
		return fn(mesh, local, remote, request, uintptr(math.Float32bits(threshold)), err)
	}
}
