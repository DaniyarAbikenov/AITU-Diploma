// Reading a statement on the person's device (parse-worker.ts). The file never leaves the browser on this path: what
// goes to the server is the operations, and only the text of each the person has seen (`masked` or `merchant`).
import type { ParsedStatementBody } from "@/shared/api/types";

export type LocalRow = {
  bookedOn: string;
  amountMinor: number;
  /** As the bank printed it. Stays in the browser unless the person turns the hiding off. */
  merchant: string;
  /** The same with names, ИИН, IBAN, card and phone numbers cut (backend/app/parsers/redact.py). */
  masked: string;
  currency: string;
  internal: boolean;
  ref: string | null;
  category: string | null;
  deal: string | null;
};
export type LocalStatement = Omit<ParsedStatementBody, "rows" | "accountId"> & { rows: LocalRow[] };

/** `unreadable`, `bank`, `certificate`, `empty`, `failed`: the parser said so. `engine`: the browser could not run it. */
export type LocalErrorCode =
  "unreadable" | "bank" | "certificate" | "empty" | "failed" | "engine" | "timeout";
export class LocalParseError extends Error {
  constructor(
    public code: LocalErrorCode,
    message: string,
  ) {
    super(message);
  }
}

/** Longest the browser is given for one file before it is stopped and the server is offered. */
export const LOCAL_TIMEOUT_MS = 90_000;

let worker: Worker | null = null;
let seq = 0;

/** The browser can run it and this build carries the reader. */
export async function localParseAvailable(): Promise<boolean> {
  if (typeof Worker === "undefined" || typeof WebAssembly === "undefined") return false;
  try {
    const r = await fetch("/parse/manifest.json", { cache: "no-cache" });
    return r.ok && ((await r.json()) as { available?: boolean }).available === true;
  } catch {
    return false;
  }
}

export function parseOnDevice(
  file: File,
  stage?: (s: "loading" | "reading") => void,
): Promise<LocalStatement> {
  return new Promise((resolve, reject) => {
    const w = (worker ??= new Worker(new URL("./parse-worker.ts", import.meta.url), {
      type: "module",
    }));
    const id = ++seq;
    const stop = setTimeout(() => {
      w.terminate();
      worker = null;
      reject(new LocalParseError("timeout", "timeout"));
    }, LOCAL_TIMEOUT_MS);
    const on = (e: MessageEvent) => {
      if (e.data.id !== id) return;
      if (e.data.stage) return stage?.(e.data.stage);
      w.removeEventListener("message", on);
      clearTimeout(stop);
      const r = e.data.result as {
        ok?: LocalStatement;
        error?: { code: LocalErrorCode; message: string };
      };
      if (r.ok) resolve(r.ok);
      else reject(new LocalParseError(r.error?.code ?? "engine", r.error?.message ?? ""));
    };
    w.addEventListener("message", on);
    w.addEventListener(
      "error",
      () => {
        clearTimeout(stop);
        worker = null;
        reject(new LocalParseError("engine", "worker"));
      },
      { once: true },
    );
    file.arrayBuffer().then(
      (data) => w.postMessage({ id, type: "parse", data, bank: "" }, [data]),
      () => reject(new LocalParseError("unreadable", "file")),
    );
  });
}

/** What is sent for the server: the text the person chose, no extra fields. */
export function toBody(
  st: LocalStatement,
  hideNames: boolean,
  accountId?: string,
): ParsedStatementBody {
  return {
    ...st,
    rows: st.rows.map(({ masked, merchant, ...r }) => ({
      ...r,
      merchant: hideNames ? masked : merchant,
    })),
    ...(accountId ? { accountId } : {}),
  };
}
