import { useFeature } from "@/shared/lib/features";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, Lock, X } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { ImportPreview, ImportReport } from "@/shared/api/types";
import { ResearchSharePanel } from "@/features/profile";
import { bankName, ru } from "@/shared/i18n/ru";
import { track } from "@/shared/lib/analytics";
import { syntheticEnabled } from "@/shared/lib/env";
import { uploadSizeError } from "@/shared/lib/http-errors";
import { batchTarget, MAX_FILES, sameNewAccount, type ImportItem } from "@/shared/lib/import-batch";
import { formatDay } from "@/shared/lib/navigator-live";
import { batchProposals } from "@/shared/lib/regular-topup";
import { moneyIn } from "@/shared/model/model";
import { Panel, Progress } from "@/shared/ui/shared";
import { accountTypeLabel } from "@/entities/account";
import { CertificateReview } from "./CertificateReview";
import { confirmed } from "@/shared/ui/hooks";
import { LoanQuestions } from "./LoanQuestions";
import { TopupProposal } from "./TopupProposal";
import type { LiveProps } from "@/shared/model/types";
import { Select } from "@/shared/ui/select";
import {
  LocalParseError,
  parseOnDevice,
  toBody,
  localParseAvailable,
} from "@/shared/lib/local-parse";
import { DeviceSettings, SentPreview } from "./device";
import { useParseSettings } from "./parse-settings";

const t = ru.imp;
/** The bank is detected on the server from each file; no hint is sent. */
const NO_HINT = "";

type ImportPanelProps = {
  /** In the import window: the window's title names it. */
  bare?: boolean;
  onDone?: (r: ImportReport) => void;
  /** Opens another screen: the payments, from the proposal of a deposit's monthly top-up. */
  go?: LiveProps["go"];
  /** A PDF sent from another app: read at once, imported only after the usual confirmation. */
  initialFile?: File | null;
  /** Why a file sent from another app was not taken (not a PDF, too big). */
  initialError?: string | null;
};

/** PDF statement import, one or several files at once: each file is read on its own → preview with the bank and the
 * target account (number from the header or the user's choice) → one confirmation for all → a report per file.
 * Nothing is written before the confirmation. Files are sent one after another: the server parses one PDF per
 * request in a separate process and limits how many a person may send. */
export function ImportPanel(props: ImportPanelProps) {
  return useFeature("imports") ? <Import {...props} /> : <p>{ru.site.importsClosed}</p>;
}

function Import({ onDone, initialFile, initialError, go, bare }: ImportPanelProps) {
  const qc = useQueryClient();
  const own = useQuery(q.accounts); // the type of an account («депозит» or «обычный счёт») is not in the preview
  const [items, setItems] = useState<ImportItem[]>([]),
    [drag, setDrag] = useState(false),
    [notice, setNotice] = useState<string | null>(initialError ?? null),
    [importing, setImporting] = useState(false),
    [slow, setSlow] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const seq = useRef(0);
  const dev = useParseSettings();
  const [canDevice, setCanDevice] = useState(false);
  useEffect(() => {
    if (dev.on) void localParseAvailable().then(setCanDevice);
  }, [dev.on]);
  // with the function off nothing here changes: the file goes to the server as before
  const onDevice = dev.on && canDevice && dev.settings.where === "device";
  const upload = dev.on ? { mask: dev.settings.hide, keepFile: dev.settings.keep } : {};
  const patch = (key: string, p: Partial<ImportItem>) =>
    setItems((list) => list.map((i) => (i.key === key ? { ...i, ...p } : i)));
  /** Only the outcome and how long it took: nothing from the file. */
  const timed = async <R,>(stage: "preview" | "import", request: Promise<R>) => {
    const from = Date.now();
    const sent = (result: "ok" | "error") =>
      track("statement_import", { bank: "auto", stage, result, duration_ms: Date.now() - from });
    try {
      const answer = await request;
      sent("ok");
      return answer;
    } catch (e) {
      sent("error");
      throw e;
    }
  };
  const readAll = async (list: ImportItem[]) => {
    for (const item of list) {
      if (item.state !== "queued") continue;
      patch(item.key, { state: "reading" });
      try {
        if (onDevice && !item.viaServer) {
          let local;
          try {
            local = await parseOnDevice(item.file);
          } catch (e) {
            const code = e instanceof LocalParseError ? e.code : "engine";
            // the file is not sent anywhere on its own: the person is asked
            patch(item.key, {
              state: "failed",
              canServer: true,
              error: code === "certificate" ? ru.imp.device.certificate : ru.imp.device.failed,
            });
            track("statement_import", {
              bank: "auto",
              stage: "device",
              result: code,
              duration_ms: 0,
            });
            continue;
          }
          const p = await timed("preview", api.previewParsed(toBody(local, dev.settings.hide)));
          patch(item.key, {
            state: "ready",
            local,
            preview: p,
            target: p.suggestedAccountId ?? "new",
          });
          continue;
        }
        const p: ImportPreview = await timed(
          "preview",
          dev.on
            ? api.previewStatement(NO_HINT, item.file, upload)
            : api.previewStatement(NO_HINT, item.file),
        );
        patch(item.key, { state: "ready", preview: p, target: p.suggestedAccountId ?? "new" });
      } catch (e) {
        patch(item.key, { state: "failed", error: (e as Error).message });
      }
    }
  };
  const add = (files: File[]) => {
    if (!files.length) return;
    const room = Math.max(0, MAX_FILES - items.filter((i) => i.state !== "done").length);
    setNotice(files.length > room ? t.tooMany(MAX_FILES) : null);
    const fresh: ImportItem[] = files.slice(0, room).map((file) => {
      const big = uploadSizeError(file); // checked here: the server would only refuse it after the whole file was sent
      return {
        key: `f${++seq.current}`,
        file,
        state: big ? "failed" : "queued",
        error: big ?? undefined,
        target: "new",
      };
    });
    // a finished batch is cleared when new files come: its reports were already shown
    setItems((list) => [...list.filter((i) => i.state !== "done"), ...fresh]);
    void readAll(fresh);
  };
  const taken = useRef<File | null>(null);
  useEffect(() => {
    if (!initialFile || taken.current === initialFile) return;
    taken.current = initialFile;
    add([initialFile]);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per file; add() is a fresh closure every render
  }, [initialFile]);

  // a debt certificate is confirmed on its own, loan by loan
  const ready = items.filter((i) => i.state === "ready" && !i.preview?.certificate);
  const waiting = items.some((i) => i.state === "ready" && i.preview?.certificate);
  const importAll = async () => {
    setImporting(true);
    const reports: ImportReport[] = [];
    for (const item of ready) {
      patch(item.key, { state: "importing" });
      try {
        const target = batchTarget(item.target, item.preview!);
        const r = await timed(
          "import",
          item.local
            ? api.importParsed(toBody(item.local, dev.settings.hide, target))
            : dev.on
              ? api.importStatement(NO_HINT, item.file, target, upload)
              : api.importStatement(NO_HINT, item.file, target),
        );
        reports.push(r);
        patch(item.key, { state: "done", report: r });
      } catch (e) {
        patch(item.key, { state: "failed", error: (e as Error).message });
      }
    }
    setImporting(false);
    if (!reports.length) return;
    await qc.invalidateQueries();
    const last = reports[reports.length - 1];
    // one report for the whole batch: the warnings of every file, and "failed" when a file did not go in, so the
    // screen that opened the import keeps it open instead of returning
    onDone?.({
      ...last,
      parsed: reports.reduce((s, r) => s + r.parsed, 0),
      skipped: reports.reduce((s, r) => s + (r.skipped ?? 0), 0),
      duplicates: reports.reduce((s, r) => s + (r.duplicates ?? 0), 0),
      status: reports.length < ready.length ? "failed" : last.status,
      warnings: reports.flatMap((r) => r.warnings ?? []),
      notes: reports.flatMap((r) => r.notes ?? []),
      ...batchProposals(reports),
    });
  };
  const demo = useMutation({
    mutationFn: () => api.importStatement("Kaspi Bank", undefined, "auto"), // the synthetic demo statement
    onSuccess: (r) => {
      qc.invalidateQueries();
      setItems([
        {
          key: `f${++seq.current}`,
          file: new File([], t.syntheticName),
          state: "done",
          report: r,
          target: "auto",
        },
      ]);
      onDone?.(r);
    },
  });

  const reading = items.some((i) => i.state === "queued" || i.state === "reading");
  const busy = reading || importing || demo.isPending;
  useEffect(() => {
    setSlow(false);
    if (!busy) return;
    const id = setTimeout(() => setSlow(true), 8000);
    return () => clearTimeout(id);
  }, [busy]);
  const finished = items.length > 0 && !busy && !ready.length && !waiting;
  const pick = (files: FileList | null | undefined) => add(Array.from(files ?? []));

  return (
    <Panel title={t.title} bare={bare}>
      <p className="nav-small">{t.text}</p>
      {dev.on && items.length === 0 && (
        <DeviceSettings settings={dev.settings} set={dev.set} canDevice={canDevice} />
      )}
      {ready.length > 0 && (
        <p>
          <strong>{t.previewTitle}</strong>
        </p>
      )}
      {items.length > 0 && (
        <ul className="nav-import-list" aria-label={t.files(items.length)}>
          {items.map((item) => (
            <li key={item.key} className="nav-note">
              <div>
                <p className="nav-import-head">
                  <strong>{item.file.name}</strong>
                  {(item.state === "ready" || item.state === "failed") && !importing && (
                    <button
                      type="button"
                      className="nav-text-button"
                      aria-label={t.remove(item.file.name)}
                      onClick={() => setItems((list) => list.filter((i) => i.key !== item.key))}
                    >
                      <X size={14} aria-hidden />
                    </button>
                  )}
                </p>
                <ItemBody
                  go={go}
                  item={item}
                  items={items}
                  locked={importing}
                  typeOf={(id) => {
                    const a = own.data?.find((x) => x.id === id);
                    return a ? accountTypeLabel(a) : null;
                  }}
                  setTarget={(target) => patch(item.key, { target })}
                  setSaved={(saved) => patch(item.key, { state: "done", saved })}
                  hide={dev.settings.hide}
                  onServer={() => {
                    patch(item.key, {
                      state: "queued",
                      canServer: false,
                      error: undefined,
                      viaServer: true,
                    });
                    void readAll([{ ...item, state: "queued", viaServer: true }]);
                  }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
      {busy && slow && <p className="nav-small">{t.slow}</p>}
      {ready.length > 0 && (
        <div className="nav-actions">
          <button className="nav-primary" disabled={busy} onClick={() => void importAll()}>
            {ready.length > 1 ? t.confirmAll(ready.length) : t.confirm}
          </button>
          <button
            className="nav-secondary"
            disabled={busy}
            onClick={() => setItems((list) => list.filter((i) => i.state === "done"))}
          >
            {t.cancel}
          </button>
        </div>
      )}
      {finished && (
        <div className="nav-actions">
          {items.some((i) => i.state === "done") && <p className="nav-small">{t.nextStep}</p>}
          <button className="nav-secondary" onClick={() => setItems([])}>
            {t.again}
          </button>
        </div>
      )}
      {items.length === 0 ? (
        <div
          className={`nav-dropzone ${drag ? "drag" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            pick(e.dataTransfer.files);
          }}
        >
          <FileUp size={30} aria-hidden />
          {demo.isPending ? (
            <>
              <Progress value={60} label="Прогресс разбора" />
              <p className="nav-small">{t.categorizing}</p>
            </>
          ) : (
            <>
              <p>{t.drop}</p>
              <button
                className="nav-secondary"
                type="button"
                onClick={() => input.current?.click()}
              >
                {t.choose}
              </button>
              {syntheticEnabled() && (
                <button
                  className="nav-text-button"
                  type="button"
                  onClick={async () => (await confirmed(t.syntheticConfirm)) && demo.mutate()}
                >
                  {t.synthetic}
                </button>
              )}
            </>
          )}
        </div>
      ) : (
        !busy && (
          <button className="nav-text-button" type="button" onClick={() => input.current?.click()}>
            {t.addMore}
          </button>
        )
      )}
      <input
        ref={input}
        type="file"
        accept="application/pdf"
        multiple
        aria-label={t.choose}
        className="nv-file-hidden"
        onChange={(e) => {
          pick(e.target.files);
          e.target.value = "";
        }}
      />
      {(notice || demo.isError) && (
        <p className="nav-error" role="alert">
          {notice ?? demo.error?.message}
        </p>
      )}
      <details className="nav-small">
        <summary>{t.howTo}</summary>
        <ol>
          {t.howSteps.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ol>
      </details>
      <p className="nav-small">
        <Lock size={13} /> {t.privacy}
      </p>
    </Panel>
  );
}

function ItemBody({
  item,
  items,
  locked,
  typeOf,
  setTarget,
  setSaved,
  go,
  hide,
  onServer,
}: {
  hide: boolean;
  onServer: () => void;
  setSaved: (saved: NonNullable<ImportItem["saved"]>) => void;
  go?: LiveProps["go"];
  item: ImportItem;
  items: ImportItem[];
  locked: boolean;
  typeOf: (accountId: string) => string | null;
  setTarget: (target: string) => void;
}) {
  if (item.state === "queued" || item.state === "reading" || item.state === "importing")
    return (
      <>
        <Progress value={item.state === "importing" ? 80 : 40} label="Прогресс разбора" />
        <p className="nav-small">
          {item.state === "queued"
            ? t.queued
            : item.state === "reading"
              ? t.reading2
              : t.categorizing}
        </p>
      </>
    );
  if (item.state === "failed")
    return (
      <>
        <p className="nav-small nav-danger" role="alert">
          {item.error}
        </p>
        {item.canServer && (
          <>
            <button type="button" className="nav-secondary" onClick={onServer}>
              {ru.imp.device.sendFile}
            </button>
            <p className="nav-small">{ru.imp.device.sendFileHint}</p>
          </>
        )}
      </>
    );
  if (item.state === "done" && item.report) {
    const r = item.report;
    return (
      <div role="status">
        <p>{r.parsed ? t.added(r.parsed) : t.none}</p>
        {r.accountName && <p className="nav-small">{t.linkedTo(r.accountName)}</p>}
        <p className="nav-small">
          {t.review(r.needsReview)} · {t.period(formatDay(r.period.from), formatDay(r.period.to))}
        </p>
        {!!r.hinted && <p className="nav-small">{t.hinted(r.hinted)}</p>}
        {!!r.parsed && !!r.duplicates && <p className="nav-small">{t.duplicates(r.duplicates)}</p>}
        {!!r.skipped && <p className="nav-small nav-danger">{t.skipped(r.skipped)}</p>}
        {r.warnings?.map((w) => (
          <p key={w} className="nav-small nav-danger">
            {w}
          </p>
        ))}
        {r.notes?.map((n) => (
          <p key={n} className="nav-small">
            {n}
          </p>
        ))}
        <TopupProposal report={r} go={go} />
        <LoanQuestions items={r.loanQuestions ?? []} />
        <ResearchSharePanel invite />
      </div>
    );
  }
  if (item.state === "done" && item.saved)
    return (
      <p role="status">{ru.cert.done(item.saved.updated, item.saved.created, item.saved.closed)}</p>
    );
  const p = item.preview;
  if (!p) return null;
  if (p.certificate)
    return (
      <>
        <CertificateReview certificate={p.certificate} onSaved={setSaved} />
        {p.warnings?.map((w) => (
          <p key={w} className="nav-small nav-danger">
            {w}
          </p>
        ))}
      </>
    );
  return (
    <>
      <p className="nav-small">
        {t.inStatement(bankName(p.bank), p.accountName, p.numberMask ?? "")}
      </p>
      <p className="nav-small">
        {t.summary(
          p.operations,
          p.periodFrom ? formatDay(p.periodFrom) : "—",
          p.periodTo ? formatDay(p.periodTo) : "—",
        )}
      </p>
      {p.openingBalance != null && (
        <p className="nav-small">{t.opening(moneyIn(p.openingBalance, p.currency))}</p>
      )}
      {p.closingBalance != null && (
        <p className="nav-small">{t.closing(moneyIn(p.closingBalance, p.currency))}</p>
      )}
      <label className="nav-field">
        {t.target}
        <Select value={item.target} disabled={locked} onChange={(e) => setTarget(e.target.value)}>
          {p.accounts.map((a) => {
            const type = typeOf(a.id);
            return (
              <option key={a.id} value={a.id}>
                {bankName(a.bank)} · {a.name}
                {a.numberMask ? ` ${a.numberMask}` : ""}
                {type ? ` · ${type}` : ""} ({a.currency})
              </option>
            );
          })}
          <option value="new">{t.newAccount}</option>
        </Select>
      </label>
      <p
        className={
          p.matchedBy === "number" || p.matchedBy === "saved" ? "nav-small" : "nav-warning"
        }
      >
        {p.matchedBy === "number"
          ? t.byNumber
          : p.matchedBy === "saved"
            ? t.bySaved
            : p.matchedBy === "name"
              ? t.byName
              : t.noMatch}
      </p>
      {sameNewAccount(item, items) && <p className="nav-small">{t.sameNew}</p>}
      {item.local && <SentPreview local={item.local} hide={hide} />}
      {p.warnings?.map((w) => (
        <p key={w} className="nav-small nav-danger">
          {w}
        </p>
      ))}
    </>
  );
}
