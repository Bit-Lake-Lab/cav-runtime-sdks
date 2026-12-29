# @bitlakelab/cav-runtime

AI models on the user's own machine, from Node.js: the CAV Runtime downloads a model, checks
it, converts it on the device and runs it on the CPU or the GPU. Chat (streaming, tools,
reasoning), embeddings, speech to text, text to speech and image segmentation, with nothing
sent to a server.

```sh
npm install @bitlakelab/cav-runtime
```

macOS arm64 (13+), Linux x86-64 and arm64 (glibc 2.28+) and Windows x86-64, Node.js 20+. npm installs
the runtime library for your platform as `@bitlakelab/cav-runtime-<platform>`.

## Chat

```ts
import { Runtime } from "@bitlakelab/cav-runtime";

const rt = Runtime.open();
await rt.ensure("smollm-135m", { onProgress: (e) => console.log(e.phase, e.done, e.total) });

const reply = await rt.chat("smollm-135m", [{ role: "user", content: "Hello!" }], { max_tokens: 64 });
console.log(reply.choices[0].message.content);

const stream = rt.chatStream("smollm-135m", [{ role: "user", content: "Tell me a story." }]);
for await (const piece of stream) process.stdout.write(piece);
console.log((await stream.response).usage);

await rt.close();
```

Save the Node.js examples as `.mjs` (an ES module, so top-level `await` works) or set
`"type": "module"` in package.json; `require("@bitlakelab/cav-runtime")` also works from CommonJS.

Every call runs on a worker thread and returns a Promise, so the event loop keeps running;
several calls may run at once. Requests and responses follow OpenAI's chat format
(`messages`, `max_tokens`, `temperature`, `tools`...), plus the runtime's `session` and
`reasoning`.

Leaving a `for await` loop early stops the model; so do an `AbortSignal`
(`rt.chat(model, messages, params, { signal })`) and returning `false` from `onText` or
`onProgress`.

## Models

```ts
const catalog = await rt.sourcesCatalog(); // ids, capabilities, sizes, licences
await rt.installed();                      // what this machine holds
await rt.remove("smollm-135m");
console.log(await rt.licenseText("smollm-135m"));
```

`Runtime.open()` uses the catalog of Bit Lake Lab's apps (`DEFAULT_CATALOG`): models from
Ollama and Hugging Face, converted on the device. Models are cached in the user's cache
folder (`defaultDataDir()`), or in `Runtime.open({ dataDir })`. Use your own models with
`Runtime.open({ source })`: a CAVS DB repository, served or as a directory.

## Answers in JSON

Add `response_format` to a chat request to hold the answer to a JSON Schema:
`{"type": "json_schema", "json_schema": {"name": "person", "strict": true, "schema": {...}}}`,
or `{"type": "json_object"}` for any object. The answer is whole JSON unless `finish_reason` is
`length`.

## More

```ts
await rt.speak("phonon-40m-en", "Hello there", { voice: "Bryony" }); // {audio: {data: <base64 WAV>}, voices}
await rt.transcribe("parakeet-tdt-0.6b-v3", { audio: { data: wavBase64 }, timestamps: true });
await rt.embed(model, ["first text", "second text"]);               // an embedding model from your source
await rt.decide("smollm-135m", {                                     // no text: a probability per option
  state: "I was charged twice.",
  questions: { team: { type: "choice", criteria: ["billing", "shipping"] } },
});
await rt.deviceInfo();
runtimeVersion();
```

Errors are `CavRuntimeError`, with the runtime's `code` (`MESH-E-NO-SPACE`,
`MESH-E-NOT-FOUND`...); a stopped call rejects with `CancelledError`. One runtime per data
folder (the runtime locks it).

Set `CAV_RUNTIME_LIBRARY` to load the runtime library from another path.

## Licence

The TypeScript code is Apache-2.0. The runtime library in the platform packages is
proprietary software of Bit Lake Lab, distributed in binary form only ([LICENSE-BINARIES.md](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/LICENSE-BINARIES.md)). You may use them free of charge, commercially too, and ship them unmodified inside your applications, with the [third-party notices](https://github.com/Bit-Lake-Lab/cav-runtime-sdks/blob/main/THIRD-PARTY-NOTICES.txt).
Each model has its publisher's licence.

Source, issues and the SDKs for other languages: https://github.com/Bit-Lake-Lab/cav-runtime-sdks
