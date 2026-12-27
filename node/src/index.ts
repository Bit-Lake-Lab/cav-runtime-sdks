// CAV Runtime for Node.js: AI models downloaded, checked and run on this machine.
export { CancelledError, CavRuntimeError } from "./errors";
export { LIBRARY_ENV, libraryPath } from "./native";
export {
  ChatStream,
  DEFAULT_CATALOG,
  Runtime,
  defaultDataDir,
  runtimeVersion,
} from "./runtime";
export type { ChatInput, ChatOptions, EnsureOptions, RuntimeOptions } from "./runtime";
export type {
  ChatChoice,
  ChatMessage,
  ChatRequest,
  ChatResponse,
  EnsureResult,
  Json,
  ProgressEvent,
} from "./types";

/** This package's version. */
export const VERSION = "0.2.0";
