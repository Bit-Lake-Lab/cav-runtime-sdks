//go:build darwin || linux

package cavruntime

import (
	"github.com/ebitengine/purego"
)

func openLibrary(path string) (uintptr, error) {
	return purego.Dlopen(path, purego.RTLD_NOW|purego.RTLD_LOCAL)
}

func bindChatOrEscalate(a *api, h uintptr) {
	purego.RegisterLibFunc(&a.chatOrEscalate, h, "cavs_mesh_chat_or_escalate")
}
