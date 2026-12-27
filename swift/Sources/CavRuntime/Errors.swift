import Foundation

/// A call the runtime refused or that failed.
public struct CavRuntimeError: Error, Sendable, CustomStringConvertible {
    /// The runtime's error code, for instance `MESH-E-NO-SPACE`,
    /// `MESH-E-SOURCE-UNREACHABLE` or `MESH-E-CANCELLED`.
    public let code: String
    public let message: String
    /// The error's type as the runtime gave it (often the same as `code`).
    public let type: String

    public init(code: String, message: String, type: String? = nil) {
        self.code = code
        self.message = message
        self.type = type ?? code
    }

    /// The call stopped because its task was cancelled or a callback asked it to.
    public var isCancelled: Bool { code == "MESH-E-CANCELLED" }

    public var description: String { "\(code): \(message)" }

    /// The error for what the runtime returned in `err`.
    static func from(json text: String?) -> CavRuntimeError {
        guard let text, !text.isEmpty else {
            return CavRuntimeError(code: "MESH-E-UNKNOWN", message: "the runtime failed without saying why")
        }
        guard let body = try? JSON(parsing: Data(text.utf8)), body.object != nil else {
            return CavRuntimeError(code: "MESH-E-UNKNOWN", message: text)
        }
        let err = body["error"].object != nil ? body["error"] : body
        let type = err["type"].string
        let code = err["code"].string ?? type ?? "MESH-E-UNKNOWN"
        return CavRuntimeError(code: code, message: err["message"].string ?? text, type: type)
    }
}
