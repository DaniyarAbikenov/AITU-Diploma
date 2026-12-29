// Runs the statements of backend/tests/parity_corpus.py through the same Pyodide, wheels and parsers.json the browser
// loads, and compares with what the server's reader gives. Needs `bun run parse:assets` first.
//   node scripts/parse-parity.mjs <corpus folder>
import { readFileSync, readdirSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { loadPyodide } from "pyodide";

const dir = process.argv[2];
const pub = new URL("../public/parse/", import.meta.url).pathname;
const manifest = JSON.parse(readFileSync(pub + "manifest.json", "utf8"));
if (!manifest.available) throw new Error("public/parse is not built: run bun run parse:assets");
const py = await loadPyodide({ indexURL: pub });
await py.loadPackage(["pillow", "cryptography", "charset-normalizer"]);
for (const w of manifest.wheels.filter((n) => /^(pdfminer|pdfplumber)/.test(n))) {
  const b = readFileSync(pub + w); // a plain ArrayBuffer: a Node Buffer is not converted
  py.unpackArchive(b.buffer.slice(b.byteOffset, b.byteOffset + b.length), "wheel");
}
for (const [path, text] of Object.entries(JSON.parse(readFileSync(pub + "parsers.json", "utf8")))) {
  py.FS.mkdirTree(("/app/" + path).replace(/\/[^/]*$/, ""));
  py.FS.writeFile("/app/" + path, text);
}
py.runPython("import sys; sys.path.insert(0, '/app')");
const want = JSON.parse(readFileSync(dir + "/expected.json", "utf8"));
let bad = 0;
for (const [name, { bank, result }] of Object.entries(want)) {
  py.FS.writeFile("/tmp/s.pdf", readFileSync(`${dir}/${name}.pdf`));
  py.globals.set("bank", bank);
  const got = JSON.parse(
    py.runPython(
      "from app.parsers.device import read_json\nread_json(open('/tmp/s.pdf','rb').read(), bank)",
    ),
  );
  const same = isDeepStrictEqual(got, result);
  if (!same) bad++;
  console.log(`${same ? "same" : "DIFFERENT"}  ${name}`);
}
if (bad) process.exit(1);
console.log(`${Object.keys(want).length} statements read the same in the browser's Python`);
