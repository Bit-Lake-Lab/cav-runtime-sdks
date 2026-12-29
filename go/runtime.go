// Package cavruntime runs AI models on the user's own machine with the CAV
// Runtime: models named by their catalog id are downloaded from their
// publisher, checked, converted and cached, then run on the CPU or GPU.
//
//	rt, err := cavruntime.Open(cavruntime.Options{})
//	if err != nil { ... }
//	defer rt.Close()
//	if _, err := rt.Ensure(ctx, "smollm-135m", nil); err != nil { ... }
//	resp, err := rt.Chat(ctx, "smollm-135m", cavruntime.ChatRequest(
//		cavruntime.Message{"role": "user", "content": "Hello!"}))
//
// The runtime library is not part of the Go module: the first Open downloads
// the one for this platform into the user's cache folder and checks it against
// the SHA-256 built into the SDK (see LibraryPath).
package cavruntime

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"unicode/utf8"
	"unsafe"
)

// DefaultCatalog is the model catalog Bit Lake Lab's apps use. With it, a
// model is named by its catalog id ("smollm-135m", "gemma-3-1b-it"...).
const DefaultCatalog = "https://cavchat-api.bitlakelab.com/v1/models/catalog"

// JSON is a JSON object, as the runtime takes and returns them.
type JSON = map[string]any

// Message is one chat message, such as {"role": "user", "content": "Hello"}.
type Message = JSON

// ChatRequest returns an OpenAI chat request with these messages. Add other
// fields to it as needed: req["max_tokens"] = 64.
func ChatRequest(messages ...Message) JSON {
	list := make([]any, len(messages))
	for i, m := range messages {
		list[i] = m
	}
	return JSON{"messages": list}
}

// DefaultDataDir is where models are kept unless Options.DataDir says
// otherwise: cav-runtime in the user's cache folder.
func DefaultDataDir() (string, error) {
	base, err := os.UserCacheDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(base, "cav-runtime"), nil
}

// Options configure Open. The zero value is a runtime that keeps its models
// in DefaultDataDir and takes them from DefaultCatalog.
type Options struct {
	// DataDir is where models are cached.
	DataDir string
	// Catalog is a catalog v5 (URL, file:// URL or path); DefaultCatalog when
	// empty, unless NoCatalog is set.
	Catalog   string
	NoCatalog bool
	// Source is a CAVS DB model source: a server's URL, https://host/r/<repo>,
	// a static export's URL or a directory. Empty: models come from Catalog only.
	Source string
	// Token is the bearer token for Source.
	Token string
	// Requires lists trust rules a model must meet, such as "signed-by <hex key>".
	Requires []string
	// Gateway is a gateway ChatOrEscalate hands questions to, GatewayToken its token.
	Gateway      string
	GatewayToken string
	// Config holds more configuration keys, passed to the runtime as they are.
	Config JSON
	// Library is the runtime library's path; empty: CAV_RUNTIME_LIBRARY, else
	// the one LibraryPath downloads.
	Library string
}

// Runtime is an open runtime. Its methods may be called from several
// goroutines at once. Close it to free its memory and its data folder.
type Runtime struct {
	a           *api
	mu          sync.Mutex
	idle        *sync.Cond
	handle      unsafe.Pointer
	active      int
	catalogOnly bool
	// Config is the configuration the runtime was opened with.
	Config JSON
}

// Open opens a runtime. One data folder serves one runtime at a time.
func Open(opts Options) (*Runtime, error) {
	a, err := loadLibrary(opts.Library)
	if err != nil {
		return nil, err
	}
	root := opts.DataDir
	if root == "" {
		if root, err = DefaultDataDir(); err != nil {
			return nil, fmt.Errorf("cav-runtime: no cache folder for the models (%v); set Options.DataDir", err)
		}
	}
	source := opts.Source
	if source == "" {
		// The runtime needs a CAVS DB source; with none, an empty folder stands
		// in, and models come from the catalog alone.
		source = filepath.Join(root, "source")
		if err := os.MkdirAll(source, 0o755); err != nil {
			return nil, fmt.Errorf("cav-runtime: %w", err)
		}
	} else if err := os.MkdirAll(root, 0o755); err != nil {
		return nil, fmt.Errorf("cav-runtime: %w", err)
	}
	cfg := JSON{"data_dir": root, "source": source}
	if !opts.NoCatalog {
		cfg["catalog"] = DefaultCatalog
		if opts.Catalog != "" {
			cfg["catalog"] = opts.Catalog
		}
	}
	for k, v := range map[string]string{"cavs_token": opts.Token, "gateway": opts.Gateway, "gateway_token": opts.GatewayToken} {
		if v != "" {
			cfg[k] = v
		}
	}
	if len(opts.Requires) > 0 {
		cfg["requires"] = opts.Requires
	}
	for k, v := range opts.Config {
		cfg[k] = v
	}
	text, err := json.Marshal(cfg)
	if err != nil {
		return nil, fmt.Errorf("cav-runtime: %w", err)
	}
	var errp *byte
	h := a.open(string(text), &errp)
	if h == nil {
		return nil, errorFromJSON(a.take(errp))
	}
	r := &Runtime{a: a, handle: h, catalogOnly: opts.Source == "", Config: cfg}
	r.idle = sync.NewCond(&r.mu)
	return r, nil
}

// Close frees the runtime once the calls in flight have returned, and refuses
// calls after it. Calling it twice is fine.
func (r *Runtime) Close() error {
	r.mu.Lock()
	h := r.handle
	r.handle = nil
	for r.active > 0 {
		r.idle.Wait()
	}
	r.mu.Unlock()
	if h != nil {
		r.a.close(h)
	}
	return nil
}

func (r *Runtime) begin() (unsafe.Pointer, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.handle == nil {
		return nil, &Error{Code: "MESH-E-INVALID", Message: "the runtime is closed", Type: "MESH-E-INVALID"}
	}
	r.active++
	return r.handle, nil
}

func (r *Runtime) end() {
	r.mu.Lock()
	r.active--
	r.idle.Broadcast()
	r.mu.Unlock()
}

// do runs one C call with the runtime's handle and decodes what it returns.
func (r *Runtime) do(fn func(h unsafe.Pointer, errp **byte) *byte) (JSON, error) {
	h, err := r.begin()
	if err != nil {
		return nil, err
	}
	defer r.end()
	var errp *byte
	p := fn(h, &errp)
	if p == nil {
		return nil, errorFromJSON(r.a.take(errp))
	}
	var out JSON
	if err := json.Unmarshal(r.a.take(p), &out); err != nil {
		return nil, fmt.Errorf("cav-runtime: the runtime's answer is not a JSON object: %w", err)
	}
	return out, nil
}

func encode(v any) (string, error) {
	b, err := json.Marshal(v)
	return string(b), err
}

// handler wraps a callback for the C side: a panic in it stops the call and
// is raised again once the call has returned.
type handler struct {
	fn       func([]byte) bool
	panicked any
}

func (h *handler) call(text *byte) (ok bool) {
	defer func() {
		if p := recover(); p != nil {
			h.panicked = p
			ok = false
		}
	}()
	return h.fn(cBytes(text))
}

// stream runs a C call that takes the callback and a user pointer.
func (r *Runtime) stream(fn func([]byte) bool, call func(h unsafe.Pointer, cb, user uintptr, errp **byte) *byte) (JSON, error) {
	hd := &handler{fn: fn}
	id, done := register(hd.call)
	defer done()
	out, err := r.do(func(h unsafe.Pointer, errp **byte) *byte { return call(h, callback, id, errp) })
	if hd.panicked != nil {
		panic(hd.panicked)
	}
	return out, err
}

// ---- models -------------------------------------------------------------------

// SourcesCatalog returns the catalog set with Options.Catalog, checked against
// its signing key, with what is installed, what has an update and what this
// runtime cannot run.
func (r *Runtime) SourcesCatalog() (JSON, error) {
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.sourcesCatalog(h, e) })
}

// Catalog returns what the CAVS DB Source offers, each model at its latest version.
func (r *Runtime) Catalog() (JSON, error) {
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.catalog(h, e) })
}

// License returns the licence of a catalog model, as its publisher writes it.
func (r *Runtime) License(modelID string) (string, error) {
	out, err := r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.license(h, modelID, e) })
	if err != nil {
		return "", err
	}
	s, _ := out["text"].(string)
	return s, nil
}

// ReadFile returns a file the Source publishes beside its models:
// {"key", "bytes", "text"}, or "data" (base64) for anything that is not UTF-8.
func (r *Runtime) ReadFile(key string) (JSON, error) {
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.readFile(h, key, e) })
}

// EnsureOptions tune Ensure. A nil *EnsureOptions is the zero value.
type EnsureOptions struct {
	// OnProgress receives events such as {"model", "phase": "download", "done",
	// "total"}; return false to stop (Ensure then fails with ErrCancelled, and
	// what was downloaded stays for next time).
	OnProgress func(event JSON) bool
	// Update installs the catalog's later version when there is one.
	Update bool
	// Device is "cpu", "gpu" or "auto".
	Device string
	// Threads is the number of CPU threads; 0 lets the runtime choose.
	Threads int
	// Context is the context length, in positions; 0 lets the runtime choose.
	Context int
	// Engine picks an engine by name ("native", "llama"...).
	Engine string
	// Options holds more options, passed to the runtime as they are.
	Options JSON
}

// Ensure makes model ready: downloads what is missing, checks it, converts it
// and loads it. Cancelling ctx stops it, as OnProgress returning false does.
func (r *Runtime) Ensure(ctx context.Context, model string, opts *EnsureOptions) (JSON, error) {
	if opts == nil {
		opts = &EnsureOptions{}
	}
	o := JSON{}
	for k, v := range opts.Options {
		o[k] = v
	}
	if opts.Device != "" {
		o["device"] = opts.Device
	}
	if opts.Threads > 0 {
		o["threads"] = opts.Threads
	}
	if opts.Context > 0 {
		o["context"] = opts.Context
	}
	if opts.Engine != "" {
		o["engine"] = opts.Engine
	}
	if opts.Update {
		o["update"] = true
	}
	text, err := encode(o)
	if err != nil {
		return nil, err
	}
	onEvent := func(b []byte) bool {
		if ctx.Err() != nil {
			return false
		}
		if opts.OnProgress == nil {
			return true
		}
		var ev JSON
		_ = json.Unmarshal(b, &ev)
		return opts.OnProgress(ev)
	}
	out, err := r.stream(onEvent, func(h unsafe.Pointer, cb, user uintptr, e **byte) *byte {
		return r.a.ensureProgress(h, model, text, cb, user, e)
	})
	if err != nil {
		if ctx.Err() != nil {
			return nil, fmt.Errorf("%w: %w", ctx.Err(), err)
		}
		if re, ok := err.(*Error); ok && re.Code == "MESH-E-NOT-FOUND" && r.catalogOnly {
			return nil, &Error{Code: re.Code, Type: re.Type, Message: fmt.Sprintf("%q is not in the catalog", model)}
		}
		return nil, err
	}
	return out, nil
}

// Installed returns the models on this machine and the bytes the cache takes.
func (r *Runtime) Installed() (JSON, error) {
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.installed(h, e) })
}

// Remove unloads model and deletes what of it no other model shares:
// {"removed", "bytes_freed"}.
func (r *Runtime) Remove(model string) (JSON, error) {
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.remove(h, model, e) })
}

// Unload frees model's memory; its files stay.
func (r *Runtime) Unload(model string) (JSON, error) {
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.unload(h, model, e) })
}

// DeviceInfo returns the runtime's version and engines, and this machine's
// CPU, GPUs and memory.
func (r *Runtime) DeviceInfo() (JSON, error) {
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.deviceInfo(h, e) })
}

// ---- running models -----------------------------------------------------------

// Chat answers an OpenAI chat request (see ChatRequest) and returns an OpenAI
// chat response, with the runtime's timings under "mesh". Cancelling ctx stops
// the model: Chat then returns what it wrote, with finish_reason "cancelled",
// and ctx's error.
func (r *Runtime) Chat(ctx context.Context, model string, request JSON) (JSON, error) {
	if ctx.Done() == nil {
		text, err := encode(request)
		if err != nil {
			return nil, err
		}
		return r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.chat(h, model, text, e) })
	}
	return r.ChatStream(ctx, model, request, nil)
}

// ChatStream is Chat with the answer's text handed to onText piece by piece as
// the model writes it (whole UTF-8 characters; not its thoughts or tool
// calls). Return false from onText to stop the model; the response's
// finish_reason is then "cancelled".
func (r *Runtime) ChatStream(ctx context.Context, model string, request JSON, onText func(piece string) bool) (JSON, error) {
	text, err := encode(request)
	if err != nil {
		return nil, err
	}
	var buf utf8Buffer
	onPiece := func(b []byte) bool {
		if ctx.Err() != nil {
			return false
		}
		if onText == nil {
			return true
		}
		if s := buf.push(b); s != "" {
			return onText(s)
		}
		return true
	}
	out, err := r.stream(onPiece, func(h unsafe.Pointer, cb, user uintptr, e **byte) *byte {
		return r.a.chatStream(h, model, text, cb, user, e)
	})
	if err == nil && onText != nil {
		if s := buf.flush(); s != "" {
			onText(s)
		}
	}
	if cerr := ctx.Err(); cerr != nil {
		if err != nil {
			return out, fmt.Errorf("%w: %w", cerr, err)
		}
		return out, cerr
	}
	return out, err
}

// ChatOrEscalate answers with the local model, or with remote on the gateway
// when the local answer's confidence is below threshold.
func (r *Runtime) ChatOrEscalate(local, remote string, request JSON, threshold float32) (JSON, error) {
	text, err := encode(request)
	if err != nil {
		return nil, err
	}
	return r.do(func(h unsafe.Pointer, e **byte) *byte {
		return r.a.chatOrEscalate(h, local, remote, text, threshold, e)
	})
}

// ResetSession forgets the context a chat session kept.
func (r *Runtime) ResetSession(session string) (bool, error) {
	out, err := r.do(func(h unsafe.Pointer, e **byte) *byte { return r.a.sessionReset(h, session, e) })
	if err != nil {
		return false, err
	}
	reset, _ := out["reset"].(bool)
	return reset, nil
}

// Embed returns embeddings for an OpenAI embeddings request ({"input": ...}).
func (r *Runtime) Embed(model string, request JSON) (JSON, error) {
	return r.call(model, request, r.a.embed)
}

// Decide answers typed questions with a probability for every option, and
// generates no text: {"state": "I was charged twice.", "questions": {"team":
// {"type": "choice", "criteria": ["billing", "shipping"]}}} answers {"answers":
// {"team": {"choice": "billing", "probabilities": {...}, "confidence": 0.9}}}.
// A question's type is choice, noul (yes or no) or score. For decision models
// and chat models.
func (r *Runtime) Decide(model string, request JSON) (JSON, error) {
	return r.call(model, request, r.a.decide)
}

// Transcribe turns speech into text:
// {"audio": {"data": "<base64 WAV>"}, "timestamps": true}.
func (r *Runtime) Transcribe(model string, request JSON) (JSON, error) {
	return r.call(model, request, r.a.transcribe)
}

// SpeakOptions tune Speak.
type SpeakOptions struct {
	// Voice is one of the model's voices; empty for its default.
	Voice string
	// Speed is the speaking speed; 0 means 1.0.
	Speed float64
}

// Speak turns text into speech:
// {"audio": {"data": "<base64 WAV>", "sample_rate"}, "voices"}.
func (r *Runtime) Speak(model, text string, opts *SpeakOptions) (JSON, error) {
	body := JSON{"input": text, "speed": 1.0}
	if opts != nil {
		if opts.Speed > 0 {
			body["speed"] = opts.Speed
		}
		if opts.Voice != "" {
			body["voice"] = opts.Voice
		}
	}
	return r.call(model, body, r.a.speak)
}

// Segment runs interactive segmentation: an image and the points or strokes on it.
func (r *Runtime) Segment(model string, request JSON) (JSON, error) {
	return r.call(model, request, r.a.segment)
}

// Infer runs a tensor model (ONNX):
// {"x": {"dtype": "f32", "shape": [...], "data": [...]}}.
func (r *Runtime) Infer(model string, inputs JSON) (JSON, error) {
	return r.call(model, inputs, r.a.infer)
}

func (r *Runtime) call(model string, request JSON, fn func(unsafe.Pointer, string, string, **byte) *byte) (JSON, error) {
	text, err := encode(request)
	if err != nil {
		return nil, err
	}
	return r.do(func(h unsafe.Pointer, e **byte) *byte { return fn(h, model, text, e) })
}

// utf8Buffer turns the runtime's pieces into whole UTF-8 characters: a piece
// may end inside a character, whose rest comes with the next one.
type utf8Buffer struct{ pending []byte }

func (u *utf8Buffer) push(b []byte) string {
	data := append(u.pending, b...)
	cut := len(data)
	for i := len(data) - 1; i >= 0 && i >= len(data)-utf8.UTFMax; i-- {
		if utf8.RuneStart(data[i]) {
			if !utf8.FullRune(data[i:]) {
				cut = i
			}
			break
		}
	}
	u.pending = append([]byte(nil), data[cut:]...)
	return string(data[:cut])
}

func (u *utf8Buffer) flush() string {
	s := string(u.pending)
	u.pending = nil
	return s
}
