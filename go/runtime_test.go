package cavruntime

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// The tests that need the runtime library load CAV_RUNTIME_LIBRARY, else the one
// LibraryPath downloads. Those that run a model need CAV_RUNTIME_TEST_MODEL (a
// catalog id, for instance smollm-135m); CAV_RUNTIME_TEST_DATA shares a data
// folder between runs, so the model is downloaded once.

func dataDir(t *testing.T, sub string) string {
	if d := os.Getenv("CAV_RUNTIME_TEST_DATA"); d != "" {
		return filepath.Join(d, sub)
	}
	return filepath.Join(t.TempDir(), sub)
}

func testModel(t *testing.T) string {
	m := os.Getenv("CAV_RUNTIME_TEST_MODEL")
	if m == "" {
		t.Skip("set CAV_RUNTIME_TEST_MODEL to run a model")
	}
	return m
}

func TestNativesMatchPin(t *testing.T) {
	var spec struct {
		Runtime   string `json:"runtime"`
		Release   string `json:"release"`
		Platforms map[string]struct {
			Archive string `json:"archive"`
			SHA256  string `json:"sha256"`
			Lib     string `json:"lib"`
		} `json:"platforms"`
	}
	b, err := os.ReadFile("../natives.json")
	if err != nil {
		t.Skip("natives.json is not beside the module (not a checkout of the repository)")
	}
	if err := json.Unmarshal(b, &spec); err != nil {
		t.Fatal(err)
	}
	if spec.Runtime != RuntimeVersion || spec.Release != nativesURL {
		t.Fatalf("natives.json pins runtime %s at %s; the SDK says %s at %s", spec.Runtime, spec.Release, RuntimeVersion, nativesURL)
	}
	if len(spec.Platforms) != len(natives) {
		t.Fatalf("natives.json has %d platforms, the SDK %d", len(spec.Platforms), len(natives))
	}
	for key, n := range natives {
		p, ok := spec.Platforms[n.platform]
		if !ok || p.Archive != n.archive || p.SHA256 != n.sha256 || p.Lib != n.lib {
			t.Errorf("%s: the SDK pins %+v, natives.json %+v", key, n, p)
		}
	}
}

func TestErrorFromJSON(t *testing.T) {
	err := errorFromJSON([]byte(`{"error":{"code":"MESH-E-CANCELLED","message":"stopped","type":"cancelled"}}`))
	if !IsCancelled(err) || !errors.Is(err, ErrCancelled) {
		t.Fatalf("not cancelled: %v", err)
	}
	var re *Error
	if !errors.As(err, &re) || re.Message != "stopped" || re.Type != "cancelled" {
		t.Fatalf("got %#v", err)
	}
	if e := errorFromJSON([]byte("not json")); e.(*Error).Code != "MESH-E-UNKNOWN" || e.(*Error).Message != "not json" {
		t.Fatalf("got %#v", e)
	}
	if e := errorFromJSON(nil); e.(*Error).Code != "MESH-E-UNKNOWN" {
		t.Fatalf("got %#v", e)
	}
	if IsCancelled(errorFromJSON([]byte(`{"error":{"code":"MESH-E-NO-SPACE","message":"full"}}`))) {
		t.Fatal("MESH-E-NO-SPACE counted as cancelled")
	}
}

func TestUTF8Buffer(t *testing.T) {
	var u utf8Buffer
	word := []byte("añ€😀")
	var got strings.Builder
	for _, b := range word { // one byte at a time: every character arrives split
		got.WriteString(u.push([]byte{b}))
	}
	got.WriteString(u.flush())
	if got.String() != string(word) {
		t.Fatalf("got %q", got.String())
	}
	if s := u.push([]byte("ok")); s != "ok" {
		t.Fatalf("got %q", s)
	}
}

func TestChatRequest(t *testing.T) {
	req := ChatRequest(Message{"role": "user", "content": "hi"})
	req["max_tokens"] = 8
	b, _ := json.Marshal(req)
	if string(b) != `{"max_tokens":8,"messages":[{"content":"hi","role":"user"}]}` {
		t.Fatalf("got %s", b)
	}
}

func TestDownload(t *testing.T) {
	if os.Getenv("CAV_RUNTIME_TEST_DOWNLOAD") == "" {
		t.Skip("set CAV_RUNTIME_TEST_DOWNLOAD=1 to download the runtime library")
	}
	home := t.TempDir()
	t.Setenv(LibraryEnv, "")
	t.Setenv("HOME", home)
	t.Setenv("XDG_CACHE_HOME", filepath.Join(home, ".cache"))
	t.Setenv("LocalAppData", filepath.Join(home, "AppData", "Local"))
	p, err := LibraryPath()
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(p, home) {
		t.Fatalf("downloaded to %s, outside %s", p, home)
	}
	st, err := os.Stat(p)
	if err != nil || st.Size() < 1<<20 {
		t.Fatalf("library %s: %v", p, err)
	}
	// The second time it comes from the cache.
	t.Setenv(NoDownloadEnv, "1")
	if q, err := LibraryPath(); err != nil || q != p {
		t.Fatalf("cached: %s, %v", q, err)
	}
}

func TestOpenAndCalls(t *testing.T) {
	v, err := RuntimeLibraryVersion()
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(v, "0.11.") {
		t.Fatalf("runtime version %q", v)
	}
	rt, err := Open(Options{DataDir: dataDir(t, "open")})
	if err != nil {
		t.Fatal(err)
	}
	info, err := rt.DeviceInfo()
	if err != nil || len(info) == 0 {
		t.Fatalf("device info: %v %v", info, err)
	}
	if _, err := rt.Installed(); err != nil {
		t.Fatal(err)
	}
	rt.Close()
	rt.Close()
	var re *Error
	if _, err := rt.Installed(); !errors.As(err, &re) || re.Code != "MESH-E-INVALID" {
		t.Fatalf("a closed runtime answered: %v", err)
	}
}

func TestBadConfig(t *testing.T) {
	_, err := Open(Options{DataDir: dataDir(t, "bad"), Config: JSON{"requires": "not a list"}})
	var re *Error
	if !errors.As(err, &re) {
		t.Fatalf("got %v", err)
	}
}

func TestUnknownModel(t *testing.T) {
	rt, err := Open(Options{DataDir: dataDir(t, "unknown")})
	if err != nil {
		t.Fatal(err)
	}
	defer rt.Close()
	if _, err := rt.Ensure(context.Background(), "no-such-model-anywhere", nil); err == nil {
		t.Fatal("ensure accepted an unknown model")
	}
}

func openWithModel(t *testing.T) (*Runtime, string) {
	model := testModel(t)
	rt, err := Open(Options{DataDir: dataDir(t, "models")})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { rt.Close() })
	var phases []string
	if _, err := rt.Ensure(context.Background(), model, &EnsureOptions{OnProgress: func(ev JSON) bool {
		if p, ok := ev["phase"].(string); ok {
			phases = append(phases, p)
		}
		return true
	}}); err != nil {
		t.Fatal(err)
	}
	if len(phases) == 0 || phases[len(phases)-1] != "load" {
		t.Fatalf("phases %v", phases)
	}
	return rt, model
}

func content(resp JSON) (string, string) {
	choice := resp["choices"].([]any)[0].(map[string]any)
	msg, _ := choice["message"].(map[string]any)
	text, _ := msg["content"].(string)
	reason, _ := choice["finish_reason"].(string)
	return text, reason
}

func TestChat(t *testing.T) {
	rt, model := openWithModel(t)
	req := ChatRequest(Message{"role": "user", "content": "Say hello."})
	req["max_tokens"] = 12
	resp, err := rt.Chat(context.Background(), model, req)
	if err != nil {
		t.Fatal(err)
	}
	if text, _ := content(resp); text == "" {
		t.Fatalf("empty answer: %v", resp)
	}
	// With a context that can be cancelled, Chat streams underneath; same answer shape.
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	if resp, err = rt.Chat(ctx, model, req); err != nil {
		t.Fatal(err)
	}
	if text, _ := content(resp); text == "" {
		t.Fatalf("empty answer: %v", resp)
	}
}

func TestDecide(t *testing.T) {
	rt, model := openWithModel(t)
	out, err := rt.Decide(model, JSON{"state": "I was charged twice.", "questions": JSON{
		"team": JSON{"type": "choice", "criteria": []string{"billing", "shipping"}},
	}})
	if err != nil {
		t.Fatal(err)
	}
	answers, _ := out["answers"].(map[string]any)
	team, _ := answers["team"].(map[string]any)
	if c := team["choice"]; c != "billing" && c != "shipping" {
		t.Fatalf("not one of the options: %v", out)
	}
}

func TestStreamStopAndCancel(t *testing.T) {
	rt, model := openWithModel(t)
	req := ChatRequest(Message{"role": "user", "content": "Tell me a long story."})
	req["max_tokens"] = 64
	var pieces []string
	resp, err := rt.ChatStream(context.Background(), model, req, func(p string) bool {
		pieces = append(pieces, p)
		return len(pieces) < 3
	})
	if err != nil {
		t.Fatal(err)
	}
	if _, reason := content(resp); reason != "cancelled" || len(pieces) != 3 {
		t.Fatalf("finish_reason %q after %d pieces", reason, len(pieces))
	}
	ctx, cancel := context.WithCancel(context.Background())
	var n atomic.Int32
	resp, err = rt.ChatStream(ctx, model, req, func(string) bool {
		if n.Add(1) == 2 {
			cancel()
		}
		return true
	})
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("got %v", err)
	}
	if _, reason := content(resp); reason != "cancelled" {
		t.Fatalf("finish_reason %q", reason)
	}
}

func TestEnsureCancelled(t *testing.T) {
	model := testModel(t)
	rt, err := Open(Options{DataDir: dataDir(t, "models")})
	if err != nil {
		t.Fatal(err)
	}
	defer rt.Close()
	_, err = rt.Ensure(context.Background(), model, &EnsureOptions{OnProgress: func(JSON) bool { return false }})
	if !IsCancelled(err) {
		t.Fatalf("got %v", err)
	}
}

func TestConcurrentCallsAndClose(t *testing.T) {
	rt, model := openWithModel(t)
	req := ChatRequest(Message{"role": "user", "content": "Count to five."})
	req["max_tokens"] = 16
	done := make(chan error, 2)
	for range 2 {
		go func() { _, err := rt.Chat(context.Background(), model, req); done <- err }()
	}
	for range 2 {
		if err := <-done; err != nil {
			t.Fatal(err)
		}
	}
}
