import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { api, ApiError } from "@/shared/api/client";
import type { DataFileCounts } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";

const t = ru.privacy.transfer;
const ROWS = ["accounts", "transactions", "payments", "goals", "other"] as const;

/** The file `exportMyData` made, read and parsed, or null when it is not JSON. */
async function readJson(file: File): Promise<unknown | null> {
  try {
    return JSON.parse(await file.text());
  } catch {
    return null;
  }
}

function Counts({ counts }: { counts: DataFileCounts }) {
  return (
    <ul className="nav-small" data-testid="transfer-counts">
      {ROWS.map((k) => (
        <li key={k}>
          {t[k]}: {counts[k]}
        </li>
      ))}
    </ul>
  );
}

/** Loading an export made in another account into this one (empty): choose the file, check the figures, load. */
export function DataTransfer() {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<unknown>(null);
  const [counts, setCounts] = useState<DataFileCounts | null>(null);
  const [done, setDone] = useState<DataFileCounts | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const reset = () => {
    setFile(null);
    setCounts(null);
    setDone(null);
    setProblem(null);
  };
  const failed = (e: unknown) =>
    setProblem(e instanceof ApiError ? e.detail : (e as Error).message);
  const check = useMutation({
    mutationFn: async (f: File) => {
      const json = await readJson(f);
      if (json === null) throw new Error(t.unreadable);
      setFile(json);
      return api.previewMyImport(json);
    },
    onMutate: reset,
    onSuccess: setCounts,
    onError: failed,
  });
  const load = useMutation({
    mutationFn: () => api.importMyData(file),
    onSuccess: async (r) => {
      setCounts(null);
      setFile(null);
      setDone(r);
      await qc.invalidateQueries();
    },
    onError: failed,
  });
  const busy = check.isPending || load.isPending;
  return (
    <div className="nav-transfer">
      <div className="nav-actions">
        <button className="nav-secondary" disabled={busy} onClick={() => input.current?.click()}>
          <Upload size={16} /> {t.pick}
        </button>
        <input
          ref={input}
          type="file"
          accept="application/json,.json"
          hidden
          aria-label={t.pick}
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) check.mutate(f);
          }}
        />
      </div>
      {check.isPending && <p className="nav-small">{t.reading}</p>}
      {load.isPending && <p className="nav-small">{t.loading}</p>}
      {counts && (
        <section aria-label={t.title}>
          <h4>{t.title}</h4>
          <Counts counts={counts} />
          {counts.skipped > 0 && <p className="nav-small">{t.skipped(counts.skipped)}</p>}
          <p className="nav-small">{t.replaces}</p>
          <div className="nav-actions">
            <button className="nav-primary" disabled={busy} onClick={() => load.mutate()}>
              {t.confirm}
            </button>
            <button className="nav-secondary" disabled={busy} onClick={reset}>
              {t.cancel}
            </button>
          </div>
        </section>
      )}
      {done && (
        <section aria-label={t.doneTitle}>
          <h4>{t.doneTitle}</h4>
          <Counts counts={done} />
          {done.skipped > 0 && <p className="nav-small">{t.skipped(done.skipped)}</p>}
          <div className="nav-actions">
            <button className="nav-secondary" onClick={reset}>
              {t.close}
            </button>
          </div>
        </section>
      )}
      {problem && (
        <>
          <p className="nav-error" role="alert">
            {problem}
          </p>
          <div className="nav-actions">
            <button className="nav-secondary" onClick={reset}>
              {t.close}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
