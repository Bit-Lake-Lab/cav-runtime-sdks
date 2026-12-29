# CavRuntime for Swift

AI models on the user's own device, from Swift: the CAV Runtime downloads a model, checks it,
converts it on the device and runs it on the CPU or the GPU (Metal). Chat (streaming, tools,
reasoning), embeddings, speech to text, text to speech and image segmentation, with nothing
sent to a server.

```swift
// Package.swift
.package(url: "https://github.com/Bit-Lake-Lab/cav-runtime-sdks", from: "0.4.0"),
// and in your target:
.product(name: "CavRuntime", package: "cav-runtime-sdks"),
```

In Xcode: File > Add Package Dependencies, then this repository's URL.

macOS 13+ on Apple silicon; iOS 15+ on devices and on the simulator on Apple silicon. SwiftPM
downloads the runtime as an XCFramework of static libraries (about 140 MB, from the
`runtime-<version>` release) and checks it against the checksum in `Package.swift`. It is
linked into your app; there is no separate library to ship.

## Chat

```swift
import CavRuntime

let rt = try Runtime()
try await rt.ensure("smollm-135m") { event in
    print(event["phase"].string ?? "", event["done"].int ?? 0, event["total"].int ?? 0)
    return true
}

let reply = try await rt.chat("smollm-135m", messages: [["role": "user", "content": "Hello!"]],
                              parameters: ["max_tokens": 64])
print(reply["choices"][0]["message"]["content"].string ?? "")

for try await piece in rt.chatStream("smollm-135m", messages: [["role": "user", "content": "Tell me a story."]]) {
    print(piece, terminator: "")
}
```

Requests and responses are `JSON` values in OpenAI's chat format (`messages`, `max_tokens`,
`temperature`, `tools`...), plus the runtime's `session` and `reasoning`. `JSON` takes
literals (`["role": "user"]`), and subscripts and accessors read it (`.string`, `.int`,
`.double`, `.bool`, `.array`, `.object`).

Every call is `async` and runs off the caller's thread; several may run at once. Cancelling
the task stops the model; so do leaving a `for try await` loop early and returning `false`
from `onText` or `onProgress`.

## Models

```swift
let catalog = try await rt.sourcesCatalog() // ids, capabilities, sizes, licences
try await rt.installed()                    // what this device holds
try await rt.remove("smollm-135m")
print(try await rt.license("smollm-135m") ?? "")
```

`Runtime()` uses the catalog of Bit Lake Lab's apps (`Runtime.defaultCatalog`): models from
Ollama and Hugging Face, converted on the device. Models are cached in the app's Caches
folder (`Runtime.defaultDataDirectory`), or in `Runtime(.init(dataDirectory: ...))`. Use your
own models with `Runtime(.init(source: ...))`: a CAVS DB repository, served or as a directory.

## Answers in JSON

Add `response_format` to a chat request to hold the answer to a JSON Schema:
`{"type": "json_schema", "json_schema": {"name": "person", "strict": true, "schema": {...}}}`,
or `{"type": "json_object"}` for any object. The answer is whole JSON unless `finish_reason` is
`length`.

## More

```swift
try await rt.speak("phonon-40m-en", text: "Hello there", voice: "Bryony") // {audio: {data: <base64 WAV>}, voices}
try await rt.transcribe("parakeet-tdt-0.6b-v3", request: ["audio": ["data": .string(wavBase64)]])
try await rt.embed(model, request: ["input": "some text"])                  // an embedding model from your source
try await rt.decide("smollm-135m", request: [                               // no text: a probability per option
    "state": "I was charged twice.",
    "questions": ["team": ["type": "choice", "criteria": ["billing", "shipping"]]],
])
try await rt.deviceInfo()
print(cavRuntimeLibraryVersion)
```

Errors are `CavRuntimeError`, with the runtime's `code` (`MESH-E-NO-SPACE`,
`MESH-E-NOT-FOUND`...); `isCancelled` tells a stopped call. One runtime per data folder (the
runtime locks it). `close()` waits for the calls in flight.

## Licence

The Swift code is Apache-2.0. The runtime in the XCFramework is proprietary software of Bit
Lake Lab, distributed in binary form only ([LICENSE-BINARIES.md](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/LICENSE-BINARIES.md)). You may use them free of charge, commercially too, and ship them unmodified inside your applications, with the [third-party notices](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/THIRD-PARTY-NOTICES.txt). Each model has its
publisher's licence.
