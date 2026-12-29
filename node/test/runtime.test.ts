// Tests that load the runtime library: from the platform package, node/native/ or
// $CAV_RUNTIME_LIBRARY. Those that download a model run only when CAV_RUNTIME_TEST_MODEL
// names one (CI uses smollm-135m).
import assert from "node:assert/strict";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { after, before, describe, test } from "node:test";

import { CancelledError, CavRuntimeError, Runtime, VERSION, defaultDataDir, libraryPath, runtimeVersion } from "../src";
import { errorFromJson } from "../src/errors";

const MODEL = process.env.CAV_RUNTIME_TEST_MODEL;
const ROOT = path.join(__dirname, "..", "..", "..");
const natives = JSON.parse(fs.readFileSync(path.join(ROOT, "natives.json"), "utf8"));
const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "..", "package.json"), "utf8"));
const haveLibrary = fs.existsSync(libraryPath());
const dataDir = process.env.CAV_RUNTIME_TEST_DATA ?? fs.mkdtempSync(path.join(os.tmpdir(), "cav-runtime-"));

describe("errors and metadata", () => {
  test("errors from the runtime's JSON", () => {
    const e = errorFromJson(JSON.stringify({ error: { message: "disk full", code: "MESH-E-NO-SPACE", type: "MESH-E-NO-SPACE" } }));
    assert.ok(e instanceof CavRuntimeError);
    assert.equal(e.code, "MESH-E-NO-SPACE");
    assert.equal(e.message, "MESH-E-NO-SPACE: disk full");
    assert.ok(errorFromJson(JSON.stringify({ error: { message: "x", code: "MESH-E-CANCELLED" } })) instanceof CancelledError);
    assert.equal(errorFromJson("boom").code, "MESH-E-UNKNOWN");
    assert.equal(errorFromJson(null).code, "MESH-E-UNKNOWN");
  });

  test("VERSION matches package.json", () => {
    assert.equal(VERSION, pkg.version);
  });

  test("default data dir", () => {
    assert.ok(path.isAbsolute(defaultDataDir()));
    assert.equal(path.basename(defaultDataDir()), "cav-runtime");
  });
});

describe("runtime", { skip: !haveLibrary && "no runtime library for this platform" }, () => {
  let rt: Runtime;

  before(() => {
    rt = Runtime.open({ dataDir });
  });

  after(async () => {
    await rt?.close();
  });

  test("runtime version is the pinned one", () => {
    assert.equal(runtimeVersion(), natives.runtime);
  });

  test("device info", async () => {
    const info = await rt.deviceInfo();
    assert.equal(info.version, natives.runtime);
    assert.ok(info.engines.includes("native"));
    assert.ok(info.cpu.cores > 0);
  });

  test("close twice, calls after close", async () => {
    const other = Runtime.open({ dataDir: path.join(dataDir, "closed") });
    await other.close();
    await other.close();
    assert.ok(other.closed);
    await assert.rejects(other.installed(), (e: CavRuntimeError) => e.code === "MESH-E-INVALID");
  });

  test("bad config throws", () => {
    assert.throws(() => Runtime.open({ dataDir: path.join(dataDir, "bad"), config: { source: "" } }), (e: CavRuntimeError) => e.code === "MESH-E-INVALID");
  });

  test("installed starts empty", async () => {
    const empty = Runtime.open({ dataDir: path.join(dataDir, "empty"), catalog: null });
    try {
      assert.deepEqual((await empty.installed()).models, []);
    } finally {
      await empty.close();
    }
  });

  test("sources catalog", async () => {
    const catalog = await rt.sourcesCatalog();
    assert.equal(catalog.version, 5);
    assert.ok(catalog.models.some((m: { id: string }) => m.id === "smollm-135m"));
  });

  test("unknown model says so", async () => {
    await assert.rejects(rt.ensure("no-such-model-anywhere"), (e: CavRuntimeError) => e.code === "MESH-E-NOT-FOUND" && e.message.includes("not in the catalog"));
  });

  describe("with a model", { skip: !MODEL && "set CAV_RUNTIME_TEST_MODEL to download a model" }, () => {
    const model = MODEL as string;

    test("ensure reports progress", async () => {
      const phases: string[] = [];
      const result = await rt.ensure(model, { onProgress: (e) => void phases.push(e.phase) });
      assert.ok(result.model.startsWith(model));
      assert.equal(phases[phases.length - 1], "load");
    });

    test("chat", async () => {
      const reply = await rt.chat(model, [{ role: "user", content: "Say hello." }], { max_tokens: 8, temperature: 0 });
      assert.ok(reply.choices[0].message.content);
      assert.ok((reply.usage?.completion_tokens ?? 99) <= 8);
    });

    test("decide", async () => {
      const { answers } = await rt.decide(model, {
        state: "I was charged twice.",
        questions: { team: { type: "choice", criteria: ["billing", "shipping"] }, angry: { type: "noul" } },
      });
      assert.ok(["billing", "shipping"].includes(answers.team.choice));
      const all = Object.values<number>(answers.team.probabilities).reduce((a, b) => a + b, 0);
      assert.ok(Math.abs(all - 1) < 1e-3);
      assert.ok(answers.angry.noul >= 0 && answers.angry.noul <= 1);
    });

    test("the event loop keeps running during a call", async () => {
      let ticks = 0;
      const timer = setInterval(() => ticks++, 1);
      await rt.chat(model, [{ role: "user", content: "Tell a story." }], { max_tokens: 24 });
      clearInterval(timer);
      assert.ok(ticks > 0);
    });

    test("chat stream matches the response", async () => {
      const stream = rt.chatStream(model, [{ role: "user", content: "Count to three." }], { max_tokens: 12, temperature: 0 });
      let text = "";
      for await (const piece of stream) text += piece;
      assert.ok(text);
      assert.equal((await stream.response).choices[0].message.content, text);
    });

    test("stop from the callback", async () => {
      const seen: string[] = [];
      const reply = await rt.chat(model, [{ role: "user", content: "Tell a long story." }], { max_tokens: 64 }, {
        onText: (piece) => {
          seen.push(piece);
          return seen.length < 2;
        },
      });
      assert.equal(reply.choices[0].finish_reason, "cancelled");
      assert.equal(seen.length, 2);
    });

    test("leaving the loop stops the model", async () => {
      const stream = rt.chatStream(model, [{ role: "user", content: "Tell a long story." }], { max_tokens: 200 });
      for await (const _ of stream) break;
      assert.equal((await stream.response).choices[0].finish_reason, "cancelled");
    });

    test("an AbortSignal stops the model", async () => {
      const ac = new AbortController();
      const reply = await rt.chat(model, [{ role: "user", content: "Tell a long story." }], { max_tokens: 200 }, {
        signal: ac.signal,
        onText: () => ac.abort(),
      });
      assert.equal(reply.choices[0].finish_reason, "cancelled");
    });

    test("calls at once", async () => {
      const replies = await Promise.all(
        [1, 2, 3].map(() => rt.chat(model, [{ role: "user", content: "Hi" }], { max_tokens: 4, temperature: 0 })),
      );
      assert.equal(replies.length, 3);
    });

    test("cancel ensure", async () => {
      await assert.rejects(rt.ensure("smollm-360m", { onProgress: (e) => e.phase !== "download" }), CancelledError);
    });

    test("installed lists the model", async () => {
      const names = (await rt.installed()).models.map((m: { id?: string; name: string }) => m.id ?? m.name);
      assert.ok(names.includes(model));
    });
  });
});
