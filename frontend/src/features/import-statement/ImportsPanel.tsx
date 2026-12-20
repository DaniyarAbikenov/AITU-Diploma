import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Undo2, Upload } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { ImportItem } from "@/shared/api/types";
import { Select } from "@/shared/ui/select";
import { DialogActions } from "@/shared/ui/dialog";
import { bankName, ru } from "@/shared/i18n/ru";
import { undoLines } from "@/shared/lib/import-undo";
import { formatDay } from "@/shared/lib/navigator-live";
import { anchorId } from "@/shared/lib/nav-target";
import { Panel } from "@/shared/ui/shared";
import { FormError, Shell } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.imports;
const PAGE = 10;

/**
 * Every uploaded statement, newest first, with «Отменить импорт» on each: a statement that went to the wrong account
 * can be undone a day or a month later and uploaded again to the right one (services/import_undo.py, SoT-017).
 */
export function ImportsPanel({
  notify,
  onReupload,
  bare,
}: {
  notify: (m: string) => void;
  onReupload: () => void;
  /** A tab of the operations history: an empty list says so instead of hiding. */
  bare?: boolean;
}) {
  const list = useQuery(q.imports);
  const [limit, setLimit] = useState(PAGE);
  const [picked, setPicked] = useState<ImportItem | null>(null);
  const rows = list.data ?? [];
  if (!rows.length)
    return bare ? (
      <div className="nv-bare" id={anchorId("imports")}>
        <p className="nav-small">{list.isPending ? ru.common.loading : t.empty}</p>
        {!list.isPending && (
          <div className="nav-actions nv-ops-empty-actions">
            <button type="button" className="nav-primary" onClick={onReupload}>
              <Upload size={18} /> {ru.tools.importButton}
            </button>
          </div>
        )}
      </div>
    ) : null;
  return (
    <Panel anchor="imports" title={t.title} bare={bare}>
      <p className="nav-small">{t.hint}</p>
      <div className="nav-live-list">
        {rows.slice(0, limit).map((b) => (
          <div className="nav-live-row nv-import-row" key={b.id}>
            <div>
              <strong>
                {t.row(
                  bankName(b.bank),
                  b.accountName ?? t.noAccount,
                  b.periodFrom ? formatDay(b.periodFrom) : "…",
                  b.periodTo ? formatDay(b.periodTo) : "…",
                )}
              </strong>
              <p className="nav-small">
                {t.added(b.parsed, b.duplicates)} ·{" "}
                {t.loadedOn(formatDay(b.createdAt.slice(0, 10)))}
              </p>
            </div>
            <button
              type="button"
              className="nav-secondary"
              title={t.undoTip}
              onClick={() => setPicked(b)}
            >
              <Undo2 size={16} /> {t.undo}
            </button>
          </div>
        ))}
      </div>
      {rows.length > limit && (
        <button type="button" className="nav-secondary" onClick={() => setLimit(limit + PAGE)}>
          {t.more(rows.length - limit)}
        </button>
      )}
      <StatementLinks notify={notify} />
      {picked && (
        <UndoDialog
          item={picked}
          onClose={() => setPicked(null)}
          onDone={(n) => {
            setPicked(null);
            notify(t.done(n));
            onReupload();
          }}
        />
      )}
    </Panel>
  );
}

/** Which account each card's statements go to, as the person chose it; changing or resetting takes one click. */
function StatementLinks({ notify }: { notify: (m: string) => void }) {
  const links = useQuery(q.importLinks);
  const accounts = useQuery(q.accounts);
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["transactions", "importLinks"] });
  const change = useWrite(
    (a: { id: string; accountId: string }) => api.changeImportLink(a.id, a.accountId),
    () => {
      refresh();
      notify(t.linkDone);
    },
  );
  const reset = useWrite(
    (id: string) => api.resetImportLink(id),
    () => {
      refresh();
      notify(t.linkGone);
    },
  );
  const rows = links.data ?? [];
  if (!rows.length) return null;
  return (
    <div className="nv-import-links">
      <h3>{t.linksTitle}</h3>
      <p className="nav-small">{t.linksHint}</p>
      <div className="nav-live-list">
        {rows.map((l) => (
          <div className="nav-live-row nv-import-row" key={l.id}>
            <div>
              <strong>{t.linkRow(bankName(l.bank), l.label)}</strong>
            </div>
            <Select
              aria-label={t.linkChange}
              value={l.accountId}
              disabled={change.isPending}
              onChange={(e) => change.mutate({ id: l.id, accountId: e.target.value })}
            >
              {(accounts.data ?? [])
                .filter((a) => !l.currency || a.currency === l.currency)
                .map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
            </Select>
            <button
              type="button"
              className="nav-secondary"
              title={t.linkResetTip}
              disabled={reset.isPending}
              onClick={() => reset.mutate(l.id)}
            >
              {t.linkReset}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function UndoDialog({
  item,
  onClose,
  onDone,
}: {
  item: ImportItem;
  onClose: () => void;
  onDone: (operations: number) => void;
}) {
  const preview = useQuery({
    queryKey: ["importUndo", item.id],
    queryFn: () => api.importUndoPreview(item.id),
    gcTime: 0,
  });
  const undo = useWrite(
    (count: number) => api.undoImport(item.id, count),
    (r) => onDone(r.operations),
  );
  return (
    <Shell open title={t.dialogTitle} hint={t.dialogHint} onClose={onClose}>
      <form
        className="nav-form"
        aria-label={t.dialogTitle}
        onSubmit={(e) => {
          e.preventDefault();
          if (preview.data) undo.mutate(preview.data.operations);
        }}
      >
        <p className="nav-small">
          <strong>
            {t.row(
              bankName(item.bank),
              item.accountName ?? t.noAccount,
              item.periodFrom ? formatDay(item.periodFrom) : "…",
              item.periodTo ? formatDay(item.periodTo) : "…",
            )}
          </strong>
        </p>
        {preview.isPending && <p className="nav-small">{t.loading}</p>}
        <FormError error={preview.error} />
        {preview.data && (
          <ul className="nav-small">
            {undoLines(preview.data).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
        <FormError error={undo.error} />
        <DialogActions>
          <button className="nav-primary" disabled={!preview.data || undo.isPending}>
            {t.confirm}
          </button>
          <button type="button" className="nav-secondary" onClick={onClose}>
            {t.cancel}
          </button>
        </DialogActions>
      </form>
    </Shell>
  );
}
