# BitLakeLab.Cav.Runtime

AI models on the user's own machine, from .NET: the CAV Runtime downloads a model, checks it,
converts it on the device and runs it on the CPU or the GPU. Chat (streaming, tools,
reasoning), embeddings, speech to text, text to speech and image segmentation, with nothing
sent to a server.

```sh
dotnet add package BitLakeLab.Cav.Runtime
```

.NET 8 or later on Windows x64 (10+), macOS arm64 (13+), and Linux x64 or arm64 (glibc
2.28+). The package carries the runtime library of each of these platforms under
`runtimes/<rid>/native`.

## Chat

```csharp
using BitLakeLab.Cav.Runtime;
using System.Text.Json.Nodes; // JsonObject, used in "More" below

using var rt = new CavRuntime();
await rt.EnsureAsync("smollm-135m", new EnsureOptions
{
    OnProgress = e => { Console.WriteLine($"{e["phase"]} {e["done"]}/{e["total"]}"); return true; },
});

var request = CavRuntime.ChatRequest(CavRuntime.Message("user", "Hello!"));
request["max_tokens"] = 64;
var reply = await rt.ChatAsync("smollm-135m", request);
Console.WriteLine(reply["choices"]![0]!["message"]!["content"]);

await foreach (var piece in rt.ChatStreamAsync("smollm-135m",
    CavRuntime.ChatRequest(CavRuntime.Message("user", "Tell me a story."))))
    Console.Write(piece);
```

Requests and responses are `System.Text.Json.Nodes.JsonObject`s in OpenAI's chat format
(`messages`, `max_tokens`, `temperature`, `tools`...), plus the runtime's `session` and
`reasoning`. Each call runs on a thread of its own and returns a Task; several calls may run
at once.

Leaving an `await foreach` loop early stops the model; so do a `CancellationToken` and
returning `false` from `onText` (`ChatAsync(model, request, onText, ct)`) or from
`OnProgress`.

## Models

```csharp
var catalog = await rt.SourcesCatalogAsync(); // ids, capabilities, sizes, licences
await rt.InstalledAsync();                    // what this machine holds
await rt.RemoveAsync("smollm-135m");
Console.WriteLine(await rt.LicenseAsync("smollm-135m"));
```

`new CavRuntime()` uses the catalog of Bit Lake Lab's apps (`CavRuntime.DefaultCatalog`):
models from Ollama and Hugging Face, converted on the device. Models are cached in the user's
cache folder (`CavRuntime.DefaultDataDirectory`), or in
`new CavRuntimeOptions { DataDirectory = ... }`. Use your own models with
`new CavRuntimeOptions { Source = ... }`: a CAVS DB repository, served or as a directory.

## Answers in JSON

Add `response_format` to a chat request to hold the answer to a JSON Schema:
`{"type": "json_schema", "json_schema": {"name": "person", "strict": true, "schema": {...}}}`,
or `{"type": "json_object"}` for any object. The answer is whole JSON unless `finish_reason` is
`length`.

## More

```csharp
await rt.SpeakAsync("phonon-40m-en", "Hello there", voice: "Bryony"); // {audio: {data: <base64 WAV>}, voices}
await rt.TranscribeAsync("parakeet-tdt-0.6b-v3", new JsonObject { ["audio"] = new JsonObject { ["data"] = wavBase64 } });
await rt.EmbedAsync(model, new JsonObject { ["input"] = "some text" }); // an embedding model from your source
await rt.DecideAsync("smollm-135m", new JsonObject // no text: a probability per option
{
    ["state"] = "I was charged twice.",
    ["questions"] = new JsonObject { ["team"] = new JsonObject { ["type"] = "choice", ["criteria"] = new JsonArray("billing", "shipping") } },
});
await rt.DeviceInfoAsync();
Console.WriteLine(CavRuntime.RuntimeVersion);
```

Errors are `CavRuntimeException`, with the runtime's `Code` (`MESH-E-NO-SPACE`,
`MESH-E-NOT-FOUND`...); `IsCancelled` tells a stopped call. One runtime per data folder (the
runtime locks it). `Dispose` waits for the calls in flight.

Set `CAV_RUNTIME_LIBRARY` to load the runtime library from another path.

## Licence

The C# code is Apache-2.0. The runtime library in `runtimes/` is proprietary software of Bit
Lake Lab, distributed in binary form only ([LICENSE-BINARIES.md](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/LICENSE-BINARIES.md)). You may use them free of charge, commercially too, and ship them unmodified inside your applications, with the [third-party notices](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/THIRD-PARTY-NOTICES.txt). Each model has its
publisher's licence.

Source, issues and the SDKs for other languages: https://github.com/Bit-Lake-Lab/cav-runtime-sdks
