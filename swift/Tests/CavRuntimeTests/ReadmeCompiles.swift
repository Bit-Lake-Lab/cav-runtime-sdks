import CavRuntime

// Not run: only compiled, so the README's examples stay true to the API.
func readmeExamples(model: String, wavBase64: String) async throws {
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
    let catalog = try await rt.sourcesCatalog()
    _ = catalog
    _ = try await rt.installed()
    try await rt.remove("smollm-135m")
    print(try await rt.license("smollm-135m") ?? "")
    _ = try await rt.speak("phonon-40m-en", text: "Hello there", voice: "Bryony")
    _ = try await rt.transcribe("parakeet-tdt-0.6b-v3", request: ["audio": ["data": .string(wavBase64)]])
    _ = try await rt.embed(model, request: ["input": "some text"])
    _ = try await rt.decide("smollm-135m", request: [
        "state": "I was charged twice.",
        "questions": ["team": ["type": "choice", "criteria": ["billing", "shipping"]]],
    ])
    _ = try await rt.deviceInfo()
    print(cavRuntimeLibraryVersion)
    _ = try Runtime(.init(dataDirectory: Runtime.defaultDataDirectory))
}
