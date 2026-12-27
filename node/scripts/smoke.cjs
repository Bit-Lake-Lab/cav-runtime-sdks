// Smoke test of the installed package, as a user gets it from npm:
//   node smoke.cjs <data dir> [model]
// Loads @bitlakelab/cav-runtime from the current project, prints the runtime version,
// and with a model makes it ready and asks it something.
const { Runtime, runtimeVersion, libraryPath } = require("@bitlakelab/cav-runtime");

async function main() {
  const [dataDir, model] = process.argv.slice(2);
  console.log(`cav-runtime: runtime ${runtimeVersion()} from ${libraryPath()}`);
  const rt = Runtime.open({ dataDir });
  try {
    const info = await rt.deviceInfo();
    console.log(`engines ${info.engines.join(", ")}; ${info.cpu.cores} cores`);
    if (model) {
      await rt.ensure(model);
      let text = "";
      for await (const piece of rt.chatStream(model, [{ role: "user", content: "Say hello." }], { max_tokens: 8 })) {
        text += piece;
      }
      if (!text) throw new Error("the model wrote nothing");
      console.log(`${model}: ${JSON.stringify(text)}`);
    }
  } finally {
    await rt.close();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
