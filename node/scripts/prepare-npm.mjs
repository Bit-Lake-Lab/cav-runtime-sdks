// Prepare the npm packages for publishing, from ../natives (scripts/fetch-natives.py):
//
// - npm/<platform>/: @bitlakelab/cav-runtime-<platform>, each carrying its runtime library;
// - this package: its optionalDependencies on them, and the licence files.
//
// Usage (from node/, after `npm run build`): node scripts/prepare-npm.mjs
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(dirname(fileURLToPath(import.meta.url)));
const root = dirname(here);
const natives = JSON.parse(readFileSync(join(root, "natives.json"), "utf8"));
const mainPath = join(here, "package.json");
const main = JSON.parse(readFileSync(mainPath, "utf8"));
const version = main.version;

// npm platform -> os, cpu, libc as npm names them
const PLATFORMS = {
  "darwin-arm64": { os: "darwin", cpu: "arm64", label: "macOS arm64" },
  "linux-x64": { os: "linux", cpu: "x64", libc: "glibc", label: "Linux x86-64 (glibc 2.28 or later)" },
  "linux-arm64": { os: "linux", cpu: "arm64", libc: "glibc", label: "Linux arm64 (glibc 2.28 or later)" },
  "win32-x64": { os: "win32", cpu: "x64", label: "Windows x86-64" },
};

const licences = ["LICENSE", "NOTICE", "LICENSE-BINARIES.md", "THIRD-PARTY-NOTICES.txt"];
// What goes with the library itself.
const binaryLicences = ["LICENSE-BINARIES.md", "THIRD-PARTY-NOTICES.txt"];
for (const file of licences) copyFileSync(join(root, file), join(here, file));

const out = join(here, "npm");
rmSync(out, { recursive: true, force: true });
const optional = {};
for (const [platform, info] of Object.entries(PLATFORMS)) {
  const lib = natives.platforms[platform].lib;
  const src = join(root, "natives", platform, lib);
  if (!existsSync(src)) {
    console.error(`missing ${src}: run scripts/fetch-natives.py`);
    process.exit(1);
  }
  const dir = join(out, platform);
  mkdirSync(dir, { recursive: true });
  copyFileSync(src, join(dir, lib));
  for (const file of binaryLicences) copyFileSync(join(root, file), join(dir, file));
  const name = `@bitlakelab/cav-runtime-${platform}`;
  const pkg = {
    name,
    version,
    description: `The CAV Runtime library (${natives.runtime}) for ${info.label}, used by @bitlakelab/cav-runtime.`,
    license: "LicenseRef-CAV-Runtime-Binaries",
    author: main.author,
    homepage: main.homepage,
    repository: main.repository,
    os: [info.os],
    cpu: [info.cpu],
    ...(info.libc ? { libc: [info.libc] } : {}),
    files: [lib, ...binaryLicences],
  };
  writeFileSync(join(dir, "package.json"), JSON.stringify(pkg, null, 2) + "\n");
  writeFileSync(
    join(dir, "README.md"),
    `# ${name}\n\nThe CAV Runtime library (runtime ${natives.runtime}) for ${info.label}.\n\n` +
      `Install [@bitlakelab/cav-runtime](https://www.npmjs.com/package/@bitlakelab/cav-runtime) instead: ` +
      `it depends on this package and loads the library from it.\n\n` +
      `The library is proprietary software of Bit Lake Lab; see LICENSE-BINARIES.md.\n`,
  );
  optional[name] = version;
  console.log(`${name}@${version}: ${lib}`);
}

main.optionalDependencies = optional;
main.files = Array.from(new Set([...(main.files ?? []), ...licences]));
writeFileSync(mainPath, JSON.stringify(main, null, 2) + "\n");
console.log(`${main.name}@${version}: optionalDependencies on ${Object.keys(optional).length} platform packages`);
