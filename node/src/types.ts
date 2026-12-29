// The shapes the runtime reads and writes. They follow OpenAI's chat and embeddings
// formats; fields the runtime adds or reads beyond these are allowed.

export type Json = Record<string, any>;

export interface ChatMessage {
  role: "system" | "user" | "assistant" | "tool" | (string & {});
  content: string | Json[] | null;
  [key: string]: unknown;
}

export interface ChatRequest {
  messages: ChatMessage[];
  max_tokens?: number;
  temperature?: number;
  top_p?: number;
  top_k?: number;
  min_p?: number;
  seed?: number;
  stop?: string | string[];
  tools?: Json[];
  tool_choice?: unknown;
  /**
   * Holds the answer to JSON: `{type: "json_object"}`, or `{type: "json_schema", json_schema: {name, schema, strict}}`.
   * The answer is whole JSON unless `finish_reason` is `length`.
   */
  response_format?: Json;
  /** An id you pick: the engine keeps this conversation's context so the next turn computes only what is new. */
  session?: string;
  /** A model's thinking mode; the thoughts come back in `message.reasoning_content`. */
  reasoning?: boolean;
  adapter?: string;
  [key: string]: unknown;
}

export interface ChatChoice {
  index: number;
  message: ChatMessage & { reasoning_content?: string; tool_calls?: Json[] };
  finish_reason: "stop" | "length" | "tool_calls" | "cancelled" | (string & {});
}

export interface ChatResponse {
  choices: ChatChoice[];
  usage?: { prompt_tokens: number; completion_tokens: number; total_tokens: number; [key: string]: unknown };
  /** The runtime's report: engine, device and timings. */
  mesh?: Json;
  [key: string]: unknown;
}

/** An event while a model is made ready. */
export interface ProgressEvent {
  model: string;
  phase: "resolve" | "download" | "fetch" | "verify" | "convert" | "materialize" | "check" | "cleanup" | "load" | (string & {});
  done: number;
  /** 0 when unknown. */
  total: number;
  [key: string]: unknown;
}

export interface EnsureResult {
  model: string;
  manifest_id: string;
  bytes_fetched: number;
  offline: boolean;
  engine: string;
  load_ms?: number;
  [key: string]: unknown;
}
