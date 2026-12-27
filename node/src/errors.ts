/**
 * A call the runtime refused or that failed. `code` is the runtime's error code
 * (`MESH-E-...`), for instance `MESH-E-NO-SPACE`, `MESH-E-SOURCE-UNREACHABLE` or
 * `MESH-E-CANCELLED`.
 */
export class CavRuntimeError extends Error {
  readonly code: string;
  readonly type: string;

  constructor(message: string, code = "MESH-E-UNKNOWN", type?: string) {
    super(`${code}: ${message}`);
    this.name = "CavRuntimeError";
    this.code = code;
    this.type = type ?? code;
  }
}

/** The call stopped because a callback or an AbortSignal asked it to (`MESH-E-CANCELLED`). */
export class CancelledError extends CavRuntimeError {
  constructor(message: string, code = "MESH-E-CANCELLED", type?: string) {
    super(message, code, type);
    this.name = "CancelledError";
  }
}

/** The exception for an error the runtime returned as JSON. */
export function errorFromJson(text: string | null): CavRuntimeError {
  if (!text) {
    return new CavRuntimeError("the runtime failed without saying why");
  }
  let message = text;
  let code = "MESH-E-UNKNOWN";
  let type: string | undefined;
  try {
    const body = JSON.parse(text);
    const err = body && typeof body === "object" ? (body.error ?? body) : {};
    message = String(err.message ?? text);
    code = String(err.code ?? err.type ?? code);
    type = err.type;
  } catch {
    // not JSON: keep the text
  }
  return code === "MESH-E-CANCELLED" ? new CancelledError(message, code, type) : new CavRuntimeError(message, code, type);
}
