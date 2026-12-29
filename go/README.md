# cavruntime for Go

AI models on the user's own machine, from Go: the CAV Runtime downloads a model, checks it,
converts it on the device and runs it on the CPU or the GPU. Chat (streaming, tools,
reasoning), embeddings, speech to text, text to speech and image segmentation, with nothing
sent to a server.

```sh
go get github.com/Bit-Lake-Lab/cav-runtime-sdks/go
```

Go 1.25+ on macOS arm64 (13+), Linux x86-64 and arm64 (glibc 2.28+) and Windows x86-64.
There is no cgo: the package loads the runtime library at run time, so `CGO_ENABLED=0` and
cross-compiling work.

## The runtime library

The first `Open` downloads the library for the platform from this repository's
`runtime-<version>` release, checks its SHA-256 against the one pinned in the package, and
caches it in the user's cache folder (`cav-runtime-natives/<version>/`). Later runs use the
cache, offline too.

- `CAV_RUNTIME_LIBRARY=/path/to/libmesh_ffi.so` (or `Options.Library`) loads a library of your
  own instead: for an app that ships it beside its binary.
- `CAV_RUNTIME_NO_DOWNLOAD=1` forbids the download; then a library must be cached or named.
- `cavruntime.LibraryPath()` downloads it ahead of time (for an installer or a Docker image).

## Chat

```go
package main

import (
	"context"
	"fmt"
	"log"

	cavruntime "github.com/Bit-Lake-Lab/cav-runtime-sdks/go"
)

func main() {
	ctx := context.Background()
	rt, err := cavruntime.Open(cavruntime.Options{})
	if err != nil {
		log.Fatal(err)
	}
	defer rt.Close()

	_, err = rt.Ensure(ctx, "smollm-135m", &cavruntime.EnsureOptions{OnProgress: func(e cavruntime.JSON) bool {
		fmt.Println(e["phase"], e["done"], e["total"])
		return true
	}})
	if err != nil {
		log.Fatal(err)
	}

	req := cavruntime.ChatRequest(cavruntime.Message{"role": "user", "content": "Hello!"})
	req["max_tokens"] = 64
	reply, err := rt.Chat(ctx, "smollm-135m", req)
	if err != nil {
		log.Fatal(err)
	}
	msg := reply["choices"].([]any)[0].(map[string]any)["message"].(map[string]any)
	fmt.Println(msg["content"])

	_, err = rt.ChatStream(ctx, "smollm-135m", req, func(piece string) bool {
		fmt.Print(piece)
		return true // false stops the model
	})
	if err != nil {
		log.Fatal(err)
	}
}
```

Requests and responses are `cavruntime.JSON` (`map[string]any`) in OpenAI's chat format
(`messages`, `max_tokens`, `temperature`, `tools`...), plus the runtime's `session` and
`reasoning`. A `Runtime` may be used from several goroutines at once.

Cancelling the context stops the model (the call returns `ctx.Err()` with the partial answer);
so does returning `false` from `onText` or `OnProgress`.

## Models

```go
catalog, _ := rt.SourcesCatalog() // ids, capabilities, sizes, licences
rt.Installed()                     // what this machine holds
rt.Remove("smollm-135m")
text, _ := rt.License("smollm-135m")
```

`Open(Options{})` uses the catalog of Bit Lake Lab's apps (`DefaultCatalog`): models from
Ollama and Hugging Face, converted on the device. Models are cached in the user's cache
folder (`DefaultDataDir()`), or in `Options.DataDir`. Use your own models with
`Options.Source`: a CAVS DB repository, served or as a directory.

## Answers in JSON

Add `response_format` to a chat request to hold the answer to a JSON Schema:
`{"type": "json_schema", "json_schema": {"name": "person", "strict": true, "schema": {...}}}`,
or `{"type": "json_object"}` for any object. The answer is whole JSON unless `finish_reason` is
`length`.

## More

```go
rt.Speak("phonon-40m-en", "Hello there", &cavruntime.SpeakOptions{Voice: "Bryony"}) // {audio: {data: <base64 WAV>}, voices}
rt.Transcribe("parakeet-tdt-0.6b-v3", cavruntime.JSON{"audio": cavruntime.JSON{"data": wavBase64}})
rt.Embed(model, cavruntime.JSON{"input": "some text"}) // an embedding model from your source
rt.Decide("smollm-135m", cavruntime.JSON{ // no text: a probability per option
	"state":     "I was charged twice.",
	"questions": cavruntime.JSON{"team": cavruntime.JSON{"type": "choice", "criteria": []string{"billing", "shipping"}}},
})
rt.DeviceInfo()
cavruntime.RuntimeLibraryVersion()
```

Errors are `*cavruntime.Error`, with the runtime's `Code` (`MESH-E-NO-SPACE`,
`MESH-E-NOT-FOUND`...); `cavruntime.IsCancelled(err)` tells a stopped call. One runtime per
data folder (the runtime locks it). `Close` waits for the calls in flight.

## Licence

The Go code is Apache-2.0. The runtime library it downloads is proprietary software of Bit
Lake Lab, distributed in binary form only ([LICENSE-BINARIES.md](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/LICENSE-BINARIES.md)). You may use them free of charge, commercially too, and ship them unmodified inside your applications, with the [third-party notices](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/THIRD-PARTY-NOTICES.txt). Each model has its
publisher's licence.
