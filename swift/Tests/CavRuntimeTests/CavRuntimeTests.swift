import CavRuntime
import Foundation
import XCTest

/// Tests that need only the library run everywhere. Those that run a model need
/// CAV_RUNTIME_TEST_MODEL (a catalog id, for instance smollm-135m); CAV_RUNTIME_TEST_DATA
/// shares a data directory between runs, so the model is downloaded once.
final class CavRuntimeTests: XCTestCase {
    static let model = ProcessInfo.processInfo.environment["CAV_RUNTIME_TEST_MODEL"]
    static let dataDir: URL = {
        if let dir = ProcessInfo.processInfo.environment["CAV_RUNTIME_TEST_DATA"] { return URL(fileURLWithPath: dir) }
        return FileManager.default.temporaryDirectory.appendingPathComponent("cav-runtime-swift-\(getpid())")
    }()

    func testVersions() {
        XCTAssertEqual(cavRuntimeSDKVersion, "0.4.0")
        XCTAssertTrue(cavRuntimeLibraryVersion.hasPrefix("0.11."), cavRuntimeLibraryVersion)
    }

    func testJSONRoundTrip() throws {
        let value: JSON = ["a": 1, "b": [true, nil, "x"], "c": 1.5]
        let parsed = try JSON(parsing: Data(value.encoded().utf8))
        XCTAssertEqual(parsed, value)
        XCTAssertEqual(parsed["b"][0].bool, true)
        XCTAssertEqual(parsed["a"].int, 1)
        XCTAssertTrue(parsed["missing"].isNull)
        XCTAssertEqual(value.encoded().contains("\"a\":1"), true)
    }

    func testOpenCloseAndCalls() async throws {
        let rt = try Runtime(.init(dataDirectory: Self.dataDir.appendingPathComponent("open")))
        let info = try await rt.deviceInfo()
        XCTAssertFalse(info.isNull)
        _ = try await rt.installed()
        rt.close()
        rt.close()
        XCTAssertTrue(rt.isClosed)
        do {
            _ = try await rt.installed()
            XCTFail("a closed runtime answered")
        } catch let e as CavRuntimeError {
            XCTAssertEqual(e.code, "MESH-E-INVALID")
        }
    }

    func testBadConfigFails() {
        let dir = Self.dataDir.appendingPathComponent("bad")
        XCTAssertThrowsError(try Runtime(.init(dataDirectory: dir, config: ["requires": "not a list"]))) { error in
            XCTAssertTrue(error is CavRuntimeError, "\(error)")
        }
    }

    func testUnknownModel() async throws {
        let rt = try Runtime(.init(dataDirectory: Self.dataDir.appendingPathComponent("unknown")))
        defer { rt.close() }
        do {
            try await rt.ensure("no-such-model-anywhere")
            XCTFail("ensure accepted an unknown model")
        } catch let e as CavRuntimeError {
            XCTAssertFalse(e.code.isEmpty)
        }
    }

    // MARK: - with a model

    func testChat() async throws {
        let model = try XCTUnwrap(Self.model, "set CAV_RUNTIME_TEST_MODEL")
        let rt = try Runtime(.init(dataDirectory: Self.dataDir))
        defer { rt.close() }
        let phases = Phases()
        try await rt.ensure(model) { event in
            phases.add(event["phase"].string)
            return true
        }
        let reply = try await rt.chat(model, messages: [["role": "user", "content": "Say hello."]], parameters: ["max_tokens": 12])
        XCTAssertFalse((reply["choices"][0]["message"]["content"].string ?? "").isEmpty)
        XCTAssertTrue(phases.values.contains("load"), "\(phases.values)")
    }

    func testDecide() async throws {
        let model = try XCTUnwrap(Self.model, "set CAV_RUNTIME_TEST_MODEL")
        let rt = try Runtime(.init(dataDirectory: Self.dataDir))
        defer { rt.close() }
        try await rt.ensure(model)
        let r = try await rt.decide(model, request: [
            "state": "I was charged twice.",
            "questions": ["team": ["type": "choice", "criteria": ["billing", "shipping"]]],
        ])
        XCTAssertTrue(["billing", "shipping"].contains(r["answers"]["team"]["choice"].string ?? ""))
    }

    func testStreamAndStop() async throws {
        let model = try XCTUnwrap(Self.model, "set CAV_RUNTIME_TEST_MODEL")
        let rt = try Runtime(.init(dataDirectory: Self.dataDir))
        defer { rt.close() }
        try await rt.ensure(model)
        var text = ""
        for try await piece in rt.chatStream(model, messages: [["role": "user", "content": "Count to ten."]], parameters: ["max_tokens": 16]) {
            text += piece
        }
        XCTAssertFalse(text.isEmpty)
        let pieces = Phases()
        let stopped = try await rt.chat(model, messages: [["role": "user", "content": "Tell me a long story."]], parameters: ["max_tokens": 64]) { piece in
            pieces.add(piece)
            return pieces.values.count < 3
        }
        XCTAssertEqual(stopped["choices"][0]["finish_reason"].string, "cancelled")
    }

    func testTaskCancellationStopsTheModel() async throws {
        let model = try XCTUnwrap(Self.model, "set CAV_RUNTIME_TEST_MODEL")
        let rt = try Runtime(.init(dataDirectory: Self.dataDir))
        defer { rt.close() }
        try await rt.ensure(model)
        let seen = Phases()
        let task = Task {
            try await rt.chat(model, messages: [["role": "user", "content": "Tell me a long story."]], parameters: ["max_tokens": 200]) { piece in
                seen.add(piece)
                return true
            }
        }
        while seen.values.isEmpty { try await Task.sleep(nanoseconds: 10_000_000) }
        task.cancel()
        let reply = try await task.value
        XCTAssertEqual(reply["choices"][0]["finish_reason"].string, "cancelled")
    }
}

final class Phases: @unchecked Sendable {
    private let lock = NSLock()
    private var items: [String] = []
    func add(_ s: String?) {
        guard let s else { return }
        lock.lock()
        items.append(s)
        lock.unlock()
    }
    var values: [String] {
        lock.lock()
        defer { lock.unlock() }
        return items
    }
}
