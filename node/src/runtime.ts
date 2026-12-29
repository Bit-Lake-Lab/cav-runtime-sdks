import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

import { CavRuntimeError, errorFromJson } from "./errors";
import { Callback, asyncSafe, fns, registerOnEvent, registerOnText, takeString, unregister } from "./native";
import type { ChatMessage, ChatRequest, ChatResponse, EnsureResult, Json, ProgressEvent } from "./types";

/**
 * The model catalog Bit Lake Lab's apps use. With it, a model is named by its catalog id
 * ("smollm-135m", "gemma-3-1b-it"...): the runtime downloads it from its publisher (Ollama,
 * Hugging Face), checks it, converts it on this machine and caches it.
 */
export const DEFAULT_CATALOG = "https://cavchat-api.bitlakelab.com/v1/models/catalog";

/** The version of the runtime library this package loads (for instance `0.11.0`). */
export function runtimeVersion(): string {
  return fns().version() as string;
}

/** Where models are kept unless `dataDir` says otherwise: the user's cache folder. */
export function defaultDataDir(): string {
  const home = os.homedir();
  let base: string;
  if (process.platform === "darwin") {
    base = path.join(home, "Library", "Caches");
  } else if (process.platform === "win32") {
    base = process.env.LOCALAPPDATA || path.join(home, "AppData", "Local");
  } else {
    base = process.env.XDG_CACHE_HOME || path.join(home, ".cache");
  }
  return path.join(base, "cav-runtime");
}

export interface RuntimeOptions {
  /** Where models are cached; {@link defaultDataDir} when left out. */
  dataDir?: string;
  /** A catalog v5 (URL, file:// URL or path); {@link DEFAULT_CATALOG} by default, `null` for none. */
  catalog?: string | null;
  /** A CAVS DB model source: a server's URL, https://host/r/<repo>, a static export's URL or a directory. Left out, models come from `catalog` only. */
  source?: string;
  /** Bearer token for `source`. */
  token?: string;
  /** Trust rules a model must meet, such as `["signed-by <hex key>"]`. */
  requires?: string[];
  /** A gateway that {@link Runtime.chatOrEscalate} hands questions to. */
  gateway?: string;
  gatewayToken?: string;
  /** More configuration keys, passed to the runtime as they are. */
  config?: Json;
}

export interface EnsureOptions {
  /** Events while the model is made ready; return `false` to stop. */
  onProgress?: (event: ProgressEvent) => boolean | void;
  /** Stops the download: the call then fails with {@link CancelledError}. */
  signal?: AbortSignal;
  /** Install the catalog's later version when there is one. */
  update?: boolean;
  device?: "cpu" | "gpu" | "auto";
  threads?: number;
  /** Context length, in positions. */
  context?: number;
  /** An engine by name ("native", "llama"...). */
  engine?: string;
  /** More options, passed to the runtime as they are. */
  options?: Json;
}

export interface ChatOptions {
  /** The answer, piece by piece as the model writes it; return `false` to stop. */
  onText?: (piece: string) => boolean | void;
  /** Stops the model; the response's finish_reason is then "cancelled". */
  signal?: AbortSignal;
}

export type ChatInput = ChatRequest | ChatMessage[];

function chatBody(request: ChatInput, params?: Partial<ChatRequest>): ChatRequest {
  const body = Array.isArray(request) ? { messages: request } : { ...request };
  return { ...body, ...(params ?? {}) } as ChatRequest;
}

type NativeFn = ((...args: unknown[]) => unknown) & { async: (...args: unknown[]) => void };

let warnedSync = false;

/**
 * An open runtime: models made ready on this machine and run on its CPU or GPU. Every call
 * runs on a worker thread and returns a Promise; several may run at once. Close it to free
 * its memory.
 */
export class Runtime {
  /** The configuration the runtime was opened with. */
  readonly config: Json;
  private handle: unknown;
  private active = 0;
  private idle: Array<() => void> = [];
  private readonly catalogOnly: boolean;

  private constructor(handle: unknown, config: Json, catalogOnly: boolean) {
    this.handle = handle;
    this.config = config;
    this.catalogOnly = catalogOnly;
  }

  /** Open a runtime. */
  static open(options: RuntimeOptions = {}): Runtime {
    const root = options.dataDir ?? defaultDataDir();
    let source = options.source;
    const catalogOnly = source === undefined;
    if (source === undefined) {
      // The runtime needs a CAVS DB source; with none, an empty folder stands in, and
      // models come from the catalog alone.
      source = path.join(root, "source");
      fs.mkdirSync(source, { recursive: true });
    }
    fs.mkdirSync(root, { recursive: true });
    const config: Json = { data_dir: root, source };
    const catalog = options.catalog === undefined ? DEFAULT_CATALOG : options.catalog;
    if (catalog !== null) config.catalog = catalog;
    if (options.token !== undefined) config.cavs_token = options.token;
    if (options.requires?.length) config.requires = options.requires;
    if (options.gateway !== undefined) config.gateway = options.gateway;
    if (options.gatewayToken !== undefined) config.gateway_token = options.gatewayToken;
    Object.assign(config, options.config ?? {});
    const err: unknown[] = [null];
    const handle = fns().open(JSON.stringify(config), err);
    if (!handle) {
      throw errorFromJson(takeString(err[0]));
    }
    return new Runtime(handle, config, catalogOnly);
  }

  get closed(): boolean {
    return this.handle === null;
  }

  /** Free the runtime once the calls in flight have returned. Safe to call twice. */
  async close(): Promise<void> {
    const handle = this.handle;
    if (handle === null) return;
    this.handle = null;
    if (this.active > 0) {
      await new Promise<void>((resolve) => this.idle.push(resolve));
    }
    fns().close(handle);
  }

  private call<T = Json>(fn: unknown, ...args: unknown[]): Promise<T> {
    if (this.handle === null) {
      return Promise.reject(new CavRuntimeError("the runtime is closed", "MESH-E-INVALID"));
    }
    const err: unknown[] = [null];
    this.active++;
    return new Promise<T>((resolve, reject) => {
      const finish = (failure: unknown, ptr: unknown) => {
        try {
          if (failure) {
            reject(failure);
          } else if (!ptr) {
            reject(errorFromJson(takeString(err[0])));
          } else {
            resolve(JSON.parse(takeString(ptr) ?? "null") as T);
          }
        } catch (e) {
          reject(e);
        } finally {
          this.active--;
          if (this.active === 0) {
            for (const wake of this.idle.splice(0)) wake();
          }
        }
      };
      const native = fn as NativeFn;
      if (asyncSafe) {
        native.async(this.handle, ...args, err, finish);
        return;
      }
      if (!warnedSync) {
        warnedSync = true;
        process.emitWarning("cav-runtime: koffi was configured by another package; runtime calls run on the main thread");
      }
      let ptr: unknown = null;
      let failure: unknown = null;
      try {
        ptr = native(this.handle, ...args, err);
      } catch (e) {
        failure = e;
      }
      finish(failure, ptr);
    });
  }

  // -- models -------------------------------------------------------------------

  /** The catalog set with `catalog`, checked against its signing key, with what is installed, what has an update and what this runtime cannot run. */
  sourcesCatalog(): Promise<Json> {
    return this.call(fns().sourcesCatalog);
  }

  /** What the CAVS DB `source` offers, each model at its latest version. */
  catalog(): Promise<Json> {
    return this.call(fns().catalog);
  }

  /** The licence of a catalog model, as its publisher writes it. */
  async licenseText(modelId: string): Promise<string | null> {
    const r = await this.call<Json>(fns().license, modelId);
    return r.text ?? null;
  }

  /** A file the `source` publishes beside its models: `{key, bytes, text}`, or `data` (base64). */
  readFile(key: string): Promise<Json> {
    return this.call(fns().readFile, key);
  }

  /** Make `model` ready: download what is missing, check it, convert it, load it. */
  async ensure(model: string, options: EnsureOptions = {}): Promise<EnsureResult> {
    const opts: Json = { ...(options.options ?? {}) };
    if (options.update) opts.update = true;
    if (options.device !== undefined) opts.device = options.device;
    if (options.threads !== undefined) opts.threads = options.threads;
    if (options.context !== undefined) opts.context = options.context;
    if (options.engine !== undefined) opts.engine = options.engine;
    let failure: unknown;
    // Without a listener, no callback: a download sends thousands of events, each one a
    // round trip to the main thread.
    const cb: Callback | null =
      options.onProgress || options.signal
        ? registerOnEvent((json) => {
            if (options.signal?.aborted) return 0;
            if (!options.onProgress) return 1;
            try {
              return options.onProgress(JSON.parse(json) as ProgressEvent) === false ? 0 : 1;
            } catch (e) {
              failure = e;
              return 0;
            }
          })
        : null;
    try {
      return await this.call<EnsureResult>(fns().ensureProgress, model, JSON.stringify(opts), cb, null);
    } catch (e) {
      if (failure) throw failure;
      if (e instanceof CavRuntimeError && e.code === "MESH-E-NOT-FOUND" && this.catalogOnly) {
        throw new CavRuntimeError(`"${model}" is not in the catalog`, e.code, e.type);
      }
      throw e;
    } finally {
      if (cb) unregister(cb);
    }
  }

  /** The models on this machine and the bytes the cache takes. */
  installed(): Promise<Json> {
    return this.call(fns().installed);
  }

  /** Unload `model` and delete what of it no other model shares: `{removed, bytes_freed}`. */
  remove(model: string): Promise<Json> {
    return this.call(fns().remove, model);
  }

  /** Free `model`'s memory; its files stay. */
  unload(model: string): Promise<Json> {
    return this.call(fns().unload, model);
  }

  /** The runtime's version and engines, and this machine's CPU, GPUs and memory. */
  deviceInfo(): Promise<Json> {
    return this.call(fns().deviceInfo);
  }

  // -- running models -----------------------------------------------------------

  /**
   * Answer a chat: an OpenAI chat request, or just its messages. `params` go into the
   * request (`{max_tokens: 64, temperature: 0}`). Returns an OpenAI chat response.
   */
  async chat(model: string, request: ChatInput, params?: Partial<ChatRequest>, options: ChatOptions = {}): Promise<ChatResponse> {
    const body = JSON.stringify(chatBody(request, params));
    if (!options.onText && !options.signal) {
      return this.call<ChatResponse>(fns().chat, model, body);
    }
    let failure: unknown;
    const cb: Callback = registerOnText((text) => {
      if (options.signal?.aborted) return 0;
      try {
        return options.onText?.(text) === false ? 0 : 1;
      } catch (e) {
        failure = e;
        return 0;
      }
    });
    try {
      const response = await this.call<ChatResponse>(fns().chatStream, model, body, cb, null);
      if (failure) throw failure;
      return response;
    } finally {
      unregister(cb);
    }
  }

  /**
   * The answer's text as the model writes it:
   *
   * ```ts
   * const stream = rt.chatStream("smollm-135m", [{ role: "user", content: "Hi" }]);
   * for await (const piece of stream) process.stdout.write(piece);
   * console.log((await stream.response).usage);
   * ```
   *
   * Leaving the loop early stops the model.
   */
  chatStream(model: string, request: ChatInput, params?: Partial<ChatRequest>): ChatStream {
    return new ChatStream((onText) => this.chat(model, request, params, { onText }));
  }

  /** Answer with the `local` model, or with `remote` on the gateway when the local answer's confidence is below `threshold`. */
  chatOrEscalate(local: string, remote: string, request: ChatInput, threshold = 0.5, params?: Partial<ChatRequest>): Promise<ChatResponse> {
    return this.call(fns().chatOrEscalate, local, remote, JSON.stringify(chatBody(request, params)), threshold);
  }

  /** Forget the context a chat `session` kept. */
  async resetSession(session: string): Promise<boolean> {
    const r = await this.call<Json>(fns().sessionReset, session);
    return Boolean(r.reset);
  }

  /** Embeddings: an OpenAI embeddings request, or just its input. Returns an OpenAI embeddings response. */
  embed(model: string, input: string | unknown[] | Json): Promise<Json> {
    const body = typeof input === "string" || Array.isArray(input) ? { input } : input;
    return this.call(fns().embed, model, JSON.stringify(body));
  }

  /** Speech to text: `{audio: {data: "<base64 WAV>"}, timestamps: true}`. */
  transcribe(model: string, request: Json): Promise<Json> {
    return this.call(fns().transcribe, model, JSON.stringify(request));
  }

  /** Text to speech: `{audio: {data: "<base64 WAV>", sample_rate}, voices}`. */
  speak(model: string, text: string, options: { voice?: string; speed?: number } = {}): Promise<Json> {
    const body: Json = { input: text, speed: options.speed ?? 1.0 };
    if (options.voice) body.voice = options.voice;
    return this.call(fns().speak, model, JSON.stringify(body));
  }

  /** Interactive segmentation: an image and the points or strokes on it. */
  segment(model: string, request: Json): Promise<Json> {
    return this.call(fns().segment, model, JSON.stringify(request));
  }

  /**
   * Typed decisions: a probability for every option, and no text generated.
   * `{state: "I was charged twice.", questions: {team: {type: "choice", criteria: ["billing", "shipping"]}}}`
   * answers `{answers: {team: {choice: "billing", probabilities: {...}, confidence: 0.9}}}`. A question's
   * type is `choice`, `noul` (yes or no) or `score`. For decision models and chat models.
   */
  decide(model: string, request: Json): Promise<Json> {
    return this.call(fns().decide, model, JSON.stringify(request));
  }

  /** Run a tensor model (ONNX): `{x: {dtype: "f32", shape: [...], data: [...]}}`. */
  infer(model: string, inputs: Json): Promise<Json> {
    return this.call(fns().infer, model, JSON.stringify(inputs));
  }
}

/** The text of a chat answer as the model writes it. Iterate it once. */
export class ChatStream implements AsyncIterable<string> {
  /** The whole OpenAI response, once the model has finished. */
  readonly response: Promise<ChatResponse>;
  private readonly pieces: string[] = [];
  private wake: (() => void) | undefined;
  private done = false;
  private stopped = false;

  constructor(start: (onText: (piece: string) => boolean) => Promise<ChatResponse>) {
    this.response = start((piece) => {
      if (this.stopped) return false;
      this.pieces.push(piece);
      this.notify();
      return true;
    }).finally(() => {
      this.done = true;
      this.notify();
    });
    // Failures reach whoever iterates or awaits `response`.
    this.response.catch(() => undefined);
  }

  private notify(): void {
    const wake = this.wake;
    this.wake = undefined;
    wake?.();
  }

  /** Stop the model; the loop ends after the pieces already written. */
  stop(): void {
    this.stopped = true;
  }

  async *[Symbol.asyncIterator](): AsyncIterator<string> {
    try {
      for (;;) {
        const piece = this.pieces.shift();
        if (piece !== undefined) {
          yield piece;
        } else if (this.done) {
          await this.response;
          return;
        } else {
          await new Promise<void>((resolve) => (this.wake = resolve));
        }
      }
    } finally {
      if (!this.done) this.stopped = true;
    }
  }
}
