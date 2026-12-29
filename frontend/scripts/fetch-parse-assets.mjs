// Puts what the browser needs to read a statement on this site's own domain: public/parse/ (Python for WebAssembly,
// the few wheels the parsers import). Nothing is loaded from another site at run time. Run before `vite build`.
//
// Pyodide itself comes from the npm package (pinned in bun.lock); the wheels are downloaded once and checked against
// the SHA-256 written here. PARSE_ASSETS_MIRROR=<folder or URL> reads them from there instead (for a build without the
// internet and for tests). If a wheel cannot be had, the build goes on and writes {"available": false} to
// public/parse/manifest.json: the function stays off and the upload by file works as before.
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const OUT = new URL("../public/parse/", import.meta.url);
const CORE = [
  "pyodide.mjs",
  "pyodide.asm.mjs",
  "pyodide.asm.wasm",
  "python_stdlib.zip",
  "pyodide-lock.json",
];
const CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const PYPI = "https://files.pythonhosted.org/packages/";
// file name, where from, SHA-256
const WHEELS = [
  [
    "pillow-12.2.0-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
    CDN,
    "e29838b7a756e4ee0f27a9cfa9a387ee0dfa2e9dd44be2dd595130b9f9d93ac3",
  ],
  [
    "cryptography-47.0.0-cp314-abi3-pyemscripten_2026_0_wasm32.whl",
    CDN,
    "0b41491ced2cf85046559cac2502e875492cbef6d332addafa680e41be27f0ad",
  ],
  [
    "cffi-2.0.0-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
    CDN,
    "9ae1a61096321cef7248e02293f42d000fa87b73a3e795705a2444290590459d",
  ],
  [
    "pycparser-3.0-py3-none-any.whl",
    CDN,
    "0b4cbc12c42e25df55343342fb0da45b189181e4f360602f9721db2016fc3a4b",
  ],
  [
    "charset_normalizer-3.4.7-py3-none-any.whl",
    CDN,
    "9e437ef92fa51f06eedeb1ef092c0a887bd24fe0d40b1e900191117ce1653121",
  ],
  [
    "six-1.17.0-py2.py3-none-any.whl",
    CDN,
    "228c50f73aa7addf2c2ccf2979c256802a59ab69cad8152b31b9443cc8140f42",
  ],
  [
    "pdfminer_six-20260107-py3-none-any.whl",
    PYPI + "20/8b/28c4eaec9d6b036a52cb44720408f26b1a143ca9bce76cc19e8f5de00ab4/",
    "366585ba97e80dffa8f00cebe303d2f381884d8637af4ce422f1df3ef38111a9",
  ],
  [
    "pdfplumber-0.11.11-py3-none-any.whl",
    PYPI + "25/27/0b40cb094fe566445fef76ff5c458b63031baf17c246b40b116d472ce2ac/",
    "81fd7c493ac69a0645a68da49320e4e2cace05d99824439accc7b5b3d955f3bc",
  ],
];

const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
const at = (name) => new URL(name, OUT);
mkdirSync(OUT, { recursive: true });
const mirror = process.env.PARSE_ASSETS_MIRROR;

async function get(name, base) {
  const from = mirror ? (mirror.endsWith("/") ? mirror : mirror + "/") : base;
  if (from.startsWith("http")) {
    const r = await fetch(from + name);
    if (!r.ok) throw new Error(`${from + name}: ${r.status}`);
    return new Uint8Array(await r.arrayBuffer());
  }
  return readFileSync(from.replace(/^file:\/\//, "") + name);
}

try {
  for (const f of CORE)
    copyFileSync(new URL(`../node_modules/pyodide/${f}`, import.meta.url), at(f));
  for (const [name, base, want] of WHEELS) {
    if (existsSync(at(name)) && sha(readFileSync(at(name))) === want) continue; // already here
    const bytes = await get(name, base);
    if (sha(bytes) !== want) throw new Error(`${name}: the SHA-256 is not the pinned one`);
    writeFileSync(at(name), bytes);
  }
  writeFileSync(
    at("manifest.json"),
    JSON.stringify({ available: true, version: "314.0.8", wheels: WHEELS.map((w) => w[0]) }) + "\n",
  );
  console.log(`public/parse: ${CORE.length} core files, ${WHEELS.length} wheels`);
} catch (e) {
  writeFileSync(at("manifest.json"), JSON.stringify({ available: false }) + "\n");
  console.warn(
    `WARNING: reading statements on the device is not built in (${e.message}). The upload by file is not affected.`,
  );
}
