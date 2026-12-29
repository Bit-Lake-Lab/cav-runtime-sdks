import CavRuntimeFFI
import Foundation

/// The SDK's version.
public let cavRuntimeSDKVersion = "0.4.0"

/// The version of the runtime library inside the package (for instance `0.11.0`).
public var cavRuntimeLibraryVersion: String { String(cString: cavs_mesh_version()) }

/// An open runtime: models made ready on this device and run on its CPU or GPU.
///
/// ```swift
/// let rt = try Runtime()
/// try await rt.ensure("smollm-135m")
/// let reply = try await rt.chat("smollm-135m", messages: [["role": "user", "content": "Hello!"]])
/// print(reply["choices"][0]["message"]["content"].string ?? "")
/// ```
///
/// Calls may come from several tasks at once; each runs on a thread of its own,
/// not on the caller's. `close()` waits for the calls in flight and refuses those after it.
public final class Runtime: @unchecked Sendable {
    /// The model catalog Bit Lake Lab's apps use. With it, a model is named by its catalog
    /// id ("smollm-135m", "gemma-3-1b-it"...): the runtime downloads it from its publisher
    /// (Ollama, Hugging Face), checks it, converts it on this device and caches it.
    public static let defaultCatalog = "https://cavchat-api.bitlakelab.com/v1/models/catalog"

    /// Where models are kept unless `Options.dataDirectory` says otherwise: `cav-runtime`
    /// in the user's Caches folder (which iOS may empty when the device runs out of space).
    public static var defaultDataDirectory: URL {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("cav-runtime", isDirectory: true)
    }

    public struct Options: Sendable {
        /// Where models are cached.
        public var dataDirectory: URL?
        /// A catalog v5 (URL, `file://` URL or path); `nil` for none.
        public var catalog: String?
        /// A CAVS DB model source: a server's URL, `https://host/r/<repo>`, a static
        /// export's URL or a directory. `nil`: models come from `catalog` only.
        public var source: String?
        /// Bearer token for `source`.
        public var token: String?
        /// Trust rules a model must meet, such as `"signed-by <hex key>"`.
        public var requires: [String]
        /// A gateway `chatOrEscalate` hands questions to, and its bearer token.
        public var gateway: String?
        public var gatewayToken: String?
        /// More configuration keys, passed to the runtime as they are.
        public var config: [String: JSON]

        public init(
            dataDirectory: URL? = nil, catalog: String? = Runtime.defaultCatalog, source: String? = nil,
            token: String? = nil, requires: [String] = [], gateway: String? = nil, gatewayToken: String? = nil,
            config: [String: JSON] = [:]
        ) {
            self.dataDirectory = dataDirectory
            self.catalog = catalog
            self.source = source
            self.token = token
            self.requires = requires
            self.gateway = gateway
            self.gatewayToken = gatewayToken
            self.config = config
        }
    }

    /// The configuration the runtime was opened with.
    public let config: JSON
    private var handle: OpaquePointer?
    private var active = 0
    private let lock = NSCondition()
    private let catalogOnly: Bool
    private static let queue = DispatchQueue(label: "com.bitlakelab.cav-runtime", qos: .userInitiated, attributes: .concurrent)

    /// Opens a runtime. One data directory serves one runtime at a time.
    public init(_ options: Options = Options()) throws {
        let root = options.dataDirectory ?? Runtime.defaultDataDirectory
        var source = options.source
        if source == nil {
            // The runtime needs a CAVS DB source; with none, an empty folder stands in,
            // and models come from the catalog alone.
            let placeholder = root.appendingPathComponent("source", isDirectory: true)
            try FileManager.default.createDirectory(at: placeholder, withIntermediateDirectories: true)
            source = placeholder.path
        } else {
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        }
        catalogOnly = options.source == nil
        var cfg: [String: JSON] = ["data_dir": .string(root.path), "source": .string(source!)]
        if let v = options.catalog { cfg["catalog"] = .string(v) }
        if let v = options.token { cfg["cavs_token"] = .string(v) }
        if !options.requires.isEmpty { cfg["requires"] = .array(options.requires.map(JSON.string)) }
        if let v = options.gateway { cfg["gateway"] = .string(v) }
        if let v = options.gatewayToken { cfg["gateway_token"] = .string(v) }
        for (k, v) in options.config { cfg[k] = v }
        config = .object(cfg)
        var err: UnsafeMutablePointer<CChar>?
        guard let h = cavs_mesh_open(config.encoded(), &err) else { throw CavRuntimeError.from(json: Runtime.take(err)) }
        handle = h
    }

    deinit { close() }

    /// Frees the runtime once the calls in flight have returned. Calling it twice is fine.
    public func close() {
        lock.lock()
        let h = handle
        handle = nil
        while active > 0 { lock.wait() }
        lock.unlock()
        if let h { cavs_mesh_close(h) }
    }

    public var isClosed: Bool {
        lock.lock()
        defer { lock.unlock() }
        return handle == nil
    }

    // MARK: - calls

    private static func take(_ p: UnsafeMutablePointer<CChar>?) -> String? {
        guard let p else { return nil }
        defer { cavs_mesh_free_string(p) }
        return String(cString: p)
    }

    /// The handle, counted as in use until `end()`; throws once the runtime is closed.
    private func begin() throws -> Handle {
        lock.lock()
        defer { lock.unlock() }
        guard let h = handle else { throw CavRuntimeError(code: "MESH-E-INVALID", message: "the runtime is closed") }
        active += 1
        return Handle(pointer: h)
    }

    private func end() {
        lock.lock()
        active -= 1
        lock.broadcast()
        lock.unlock()
    }

    typealias Body = @Sendable (OpaquePointer, UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>) -> UnsafeMutablePointer<CChar>?

    /// Runs one C call with the handle, on the runtime's queue.
    private func call(_ body: @escaping Body) async throws -> JSON {
        let h = try begin()
        return try await withCheckedThrowingContinuation { (cont: CheckedContinuation<JSON, Error>) in
            Runtime.queue.async {
                defer { self.end() }
                var err: UnsafeMutablePointer<CChar>?
                guard let p = body(h.pointer, &err) else {
                    cont.resume(throwing: CavRuntimeError.from(json: Runtime.take(err)))
                    return
                }
                let text = Runtime.take(p) ?? "null"
                do { cont.resume(returning: try JSON(parsing: Data(text.utf8))) } catch { cont.resume(throwing: error) }
            }
        }
    }

    /// A call that takes the C callback: `handler` gets each piece and returns false to stop.
    private func streaming(
        _ handler: @escaping @Sendable (Data) -> Bool,
        _ body: @escaping @Sendable (OpaquePointer, cavs_mesh_on_text, UnsafeMutableRawPointer, UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>) -> UnsafeMutablePointer<CChar>?
    ) async throws -> JSON {
        let box = Callback(handler)
        return try await withTaskCancellationHandler {
            try await call { h, err in
                let user = Unmanaged.passUnretained(box).toOpaque()
                return withExtendedLifetime(box) { body(h, cCallback, user, err) }
            }
        } onCancel: {
            box.cancel()
        }
    }

    // MARK: - models

    /// The catalog set with `Options.catalog`, checked against its signing key, with what
    /// is installed, what has an update and what this runtime cannot run.
    public func sourcesCatalog() async throws -> JSON { try await call { cavs_mesh_sources_catalog($0, $1) } }

    /// What the CAVS DB `source` offers, each model at its latest version.
    public func catalog() async throws -> JSON { try await call { cavs_mesh_catalog($0, $1) } }

    /// The licence of a catalog model, as its publisher writes it.
    public func license(_ modelID: String) async throws -> String? {
        try await call { cavs_mesh_license($0, modelID, $1) }["text"].string
    }

    /// A file the `source` publishes beside its models: `{"key", "bytes", "text"}`, or
    /// `"data"` (base64) for anything that is not UTF-8.
    public func readFile(_ key: String) async throws -> JSON { try await call { cavs_mesh_read_file($0, key, $1) } }

    /// Makes `model` ready: downloads what is missing, checks it, converts it, loads it.
    ///
    /// `onProgress` receives events such as `{"model", "phase": "download", "done", "total"}`;
    /// return `false` from it, or cancel the task, to stop (the call then throws an error
    /// whose `isCancelled` is true; what was downloaded stays for next time).
    @discardableResult
    public func ensure(
        _ model: String, update: Bool = false, device: String? = nil, threads: Int? = nil, context: Int? = nil,
        engine: String? = nil, options: [String: JSON] = [:], onProgress: (@Sendable (JSON) -> Bool)? = nil
    ) async throws -> JSON {
        var opts = options
        if let device { opts["device"] = .string(device) }
        if let threads { opts["threads"] = .number(Double(threads)) }
        if let context { opts["context"] = .number(Double(context)) }
        if let engine { opts["engine"] = .string(engine) }
        if update { opts["update"] = true }
        let text = JSON.object(opts).encoded()
        do {
            return try await streaming({ data in
                guard let onProgress else { return true }
                return onProgress((try? JSON(parsing: data)) ?? .null)
            }) { h, cb, user, err in cavs_mesh_ensure_progress(h, model, text, cb, user, err) }
        } catch let e as CavRuntimeError where e.code == "MESH-E-NOT-FOUND" && catalogOnly {
            throw CavRuntimeError(code: e.code, message: "'\(model)' is not in the catalog", type: e.type)
        }
    }

    /// The models on this device and the bytes the cache takes.
    public func installed() async throws -> JSON { try await call { cavs_mesh_installed($0, $1) } }

    /// Unloads `model` and deletes what of it no other model shares: `{"removed", "bytes_freed"}`.
    @discardableResult
    public func remove(_ model: String) async throws -> JSON { try await call { cavs_mesh_remove($0, model, $1) } }

    /// Frees `model`'s memory; its files stay.
    @discardableResult
    public func unload(_ model: String) async throws -> JSON { try await call { cavs_mesh_unload($0, model, $1) } }

    /// The runtime's version and engines, and this device's CPU, GPUs and memory.
    public func deviceInfo() async throws -> JSON { try await call { cavs_mesh_device_info($0, $1) } }

    // MARK: - running models

    /// Answers an OpenAI chat request and returns an OpenAI chat response, with the
    /// runtime's timings under `"mesh"`.
    ///
    /// With `onText`, the answer is handed over piece by piece (whole characters) as the
    /// model writes it; return `false` from it, or cancel the task, to stop
    /// (`finish_reason` is then `"cancelled"`).
    public func chat(_ model: String, request: JSON, onText: (@Sendable (String) -> Bool)? = nil) async throws -> JSON {
        let text = request.encoded()
        let utf8 = UTF8Buffer()
        return try await streaming({ data in
            guard let onText else { return true }
            let piece = utf8.push(data)
            return piece.isEmpty || onText(piece)
        }) { h, cb, user, err in cavs_mesh_chat_stream(h, model, text, cb, user, err) }
    }

    /// `chat` with just the messages; `parameters` go into the request (`["max_tokens": 64]`).
    public func chat(
        _ model: String, messages: [JSON], parameters: [String: JSON] = [:], onText: (@Sendable (String) -> Bool)? = nil
    ) async throws -> JSON {
        var body = parameters
        body["messages"] = .array(messages)
        return try await chat(model, request: .object(body), onText: onText)
    }

    /// The answer's text as the model writes it. Leaving the loop early stops the model.
    ///
    /// ```swift
    /// for try await piece in rt.chatStream("smollm-135m", messages: [["role": "user", "content": "Hi"]]) {
    ///     print(piece, terminator: "")
    /// }
    /// ```
    public func chatStream(_ model: String, messages: [JSON], parameters: [String: JSON] = [:]) -> AsyncThrowingStream<String, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    _ = try await self.chat(model, messages: messages, parameters: parameters) { piece in
                        if case .terminated = continuation.yield(piece) { return false }
                        return !Task.isCancelled
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    /// Answers with the `local` model, or with `remote` on the gateway when the local
    /// answer's confidence is below `threshold`.
    public func chatOrEscalate(local: String, remote: String, request: JSON, threshold: Float = 0.5) async throws -> JSON {
        let text = request.encoded()
        return try await call { cavs_mesh_chat_or_escalate($0, local, remote, text, threshold, $1) }
    }

    /// Forgets the context a chat `session` kept.
    @discardableResult
    public func resetSession(_ session: String) async throws -> Bool {
        try await call { cavs_mesh_session_reset($0, session, $1) }["reset"].bool ?? false
    }

    /// Embeddings: an OpenAI embeddings request (`["input": ...]`).
    public func embed(_ model: String, request: JSON) async throws -> JSON {
        let text = request.encoded()
        return try await call { cavs_mesh_embed($0, model, text, $1) }
    }

    /// Speech to text: `["audio": ["data": "<base64 WAV>"], "timestamps": true]`.
    public func transcribe(_ model: String, request: JSON) async throws -> JSON {
        let text = request.encoded()
        return try await call { cavs_mesh_transcribe($0, model, text, $1) }
    }

    /// Text to speech: `{"audio": {"data": "<base64 WAV>", "sample_rate"}, "voices"}`.
    public func speak(_ model: String, text input: String, voice: String? = nil, speed: Double = 1.0) async throws -> JSON {
        var body: JSON = ["input": .string(input), "speed": .number(speed)]
        if let voice { body["voice"] = .string(voice) }
        let text = body.encoded()
        return try await call { cavs_mesh_speak($0, model, text, $1) }
    }

    /// Interactive segmentation: an image and the points or strokes on it.
    public func segment(_ model: String, request: JSON) async throws -> JSON {
        let text = request.encoded()
        return try await call { cavs_mesh_segment($0, model, text, $1) }
    }

    /// Typed decisions: a probability for every option, and no text generated.
    /// `["state": "I was charged twice.", "questions": ["team": ["type": "choice", "criteria": ["billing", "shipping"]]]]`
    /// answers `{"answers": {"team": {"choice": "billing", "probabilities": {...}, "confidence": 0.9}}}`.
    /// A question's type is `choice`, `noul` (yes or no) or `score`. For decision models and chat models.
    public func decide(_ model: String, request: JSON) async throws -> JSON {
        let text = request.encoded()
        return try await call { cavs_mesh_decide($0, model, text, $1) }
    }

    /// Runs a tensor model (ONNX): `["x": ["dtype": "f32", "shape": [...], "data": [...]]]`.
    public func infer(_ model: String, inputs: JSON) async throws -> JSON {
        let text = inputs.encoded()
        return try await call { cavs_mesh_infer($0, model, text, $1) }
    }
}

// MARK: - the C callback

/// The runtime's handle, which may be used from any thread.
private struct Handle: @unchecked Sendable {
    let pointer: OpaquePointer
}

/// What the C callback reaches through its `user` pointer.
private final class Callback: @unchecked Sendable {
    private let handler: @Sendable (Data) -> Bool
    private let lock = NSLock()
    private var cancelled = false

    init(_ handler: @escaping @Sendable (Data) -> Bool) { self.handler = handler }

    func cancel() {
        lock.lock()
        cancelled = true
        lock.unlock()
    }

    func call(_ text: UnsafePointer<CChar>?) -> Bool {
        lock.lock()
        let stop = cancelled
        lock.unlock()
        if stop { return false }
        guard let text else { return true }
        return handler(Data(bytes: text, count: strlen(text)))
    }
}

private let cCallback: cavs_mesh_on_text = { text, user in
    guard let user else { return 1 }
    return Unmanaged<Callback>.fromOpaque(user).takeUnretainedValue().call(text) ? 1 : 0
}

/// Turns the runtime's pieces into whole characters: a piece may end inside a UTF-8
/// sequence, whose rest comes with the next one.
private final class UTF8Buffer: @unchecked Sendable {
    private var pending = Data()

    func push(_ data: Data) -> String {
        pending.append(data)
        var cut = pending.count
        var i = pending.count - 1
        while i >= 0, i >= pending.count - 4 {
            let b = pending[pending.startIndex + i]
            if b & 0xC0 != 0x80 {
                let need = b >= 0xF0 ? 4 : b >= 0xE0 ? 3 : b >= 0xC0 ? 2 : 1
                if pending.count - i < need { cut = i }
                break
            }
            i -= 1
        }
        let whole = pending.prefix(cut)
        pending = Data(pending.suffix(from: pending.startIndex + cut))
        return String(decoding: whole, as: UTF8.self)
    }
}
