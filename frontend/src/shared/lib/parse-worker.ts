/// <reference lib="webworker" />
// Reads a bank statement inside the browser: the same Python parsers as the server (public/parse/parsers.json), run
// by Pyodide (Python for WebAssembly) served from this site. The file goes in, the operations come out; nothing here
// uses the network except fetching the reader itself from this site's /parse/ folder.

type Req = { id: number; type: "parse"; data: ArrayBuffer; bank: string };
type Py = {
  FS: {
    mkdirTree: (p: string) => void;
    writeFile: (p: string, d: string | Uint8Array) => void;
    unlink: (p: string) => void;
  };
  globals: { set: (k: string, v: unknown) => void };
  runPython: (code: string) => string;
  loadPackage: (names: string[]) => Promise<unknown>;
  unpackArchive: (buf: ArrayBuffer, format: string) => void;
};

const BASE = "/parse/";
let ready: Promise<Py> | null = null;
const say = (id: number, stage: string) => postMessage({ id, stage });

async function bytes(name: string): Promise<ArrayBuffer> {
  const r = await fetch(BASE + name, { credentials: "same-origin" });
  if (!r.ok) throw new Error(`${name}: ${r.status}`);
  return r.arrayBuffer();
}

async function boot(): Promise<Py> {
  const manifest = (await (await fetch(BASE + "manifest.json", { cache: "no-cache" })).json()) as {
    available: boolean;
    wheels: string[];
  };
  if (!manifest.available) throw new Error("not built");
  const { loadPyodide } = (await import(/* @vite-ignore */ BASE + "pyodide.mjs")) as {
    loadPyodide: (o: { indexURL: string }) => Promise<Py>;
  };
  const py = await loadPyodide({ indexURL: BASE });
  // the compiled wheels come through the package list of the lock file, the pure Python ones are unpacked
  await py.loadPackage(["pillow", "cryptography", "charset-normalizer"]);
  for (const w of manifest.wheels.filter(
    (n) => n.startsWith("pdfminer") || n.startsWith("pdfplumber"),
  )) {
    py.unpackArchive(await bytes(w), "wheel");
  }
  const files = (await (
    await fetch(BASE + "parsers.json", { cache: "no-cache" })
  ).json()) as Record<string, string>;
  for (const [path, text] of Object.entries(files)) {
    const full = "/app/" + path;
    py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
    py.FS.writeFile(full, text);
  }
  py.runPython("import sys; sys.path.insert(0, '/app')");
  return py;
}

onmessage = async (e: MessageEvent<Req>) => {
  const { id, data, bank } = e.data;
  try {
    say(id, "loading");
    ready ??= boot();
    const py = await ready;
    say(id, "reading");
    py.FS.writeFile("/tmp/statement.pdf", new Uint8Array(data));
    py.globals.set("bank", bank);
    try {
      const out = py.runPython(
        "from app.parsers.device import read_json\nread_json(open('/tmp/statement.pdf', 'rb').read(), bank)",
      );
      postMessage({ id, result: JSON.parse(out) });
    } finally {
      py.FS.unlink("/tmp/statement.pdf"); // the file does not stay in the worker's memory file system
    }
  } catch (err) {
    ready = null; // a failed start is tried again the next time
    postMessage({
      id,
      result: { error: { code: "engine", message: String((err as Error)?.message ?? err) } },
    });
  }
};
