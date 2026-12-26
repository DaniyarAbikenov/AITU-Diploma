import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatDateTime as when } from "@/shared/lib/format";
import { crmApi, type Problem } from "@/shared/api/support";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { rolesRu } from "@/shared/i18n/ru-admin";

const t = rolesRu.crm.problems;
const size = (n: number | null) =>
  n === null ? "" : n < 1024 * 100 ? `${Math.ceil(n / 1024)} КБ` : `${(n / 1048576).toFixed(1)} МБ`;

function Row({ p }: { p: Problem }) {
  const qc = useQueryClient();
  const [note, setNote] = useState(p.note ?? "");
  const save = useMutation({
    mutationFn: (b: { note?: string; resolved?: boolean }) => crmApi.patchProblem(p.id, b),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "problems"] }),
  });
  const download = useMutation({
    mutationFn: () => crmApi.problemFile(p.id, p.fileName ?? `problem-${p.id}`),
  });
  return (
    <li className="adm-problem">
      <p>
        {when(p.at)} · {t.kinds[p.kind] ?? p.kind} · {p.email ?? (p.userId ? `#${p.userId}` : "—")}
        {p.bank ? ` · ${t.bank}: ${p.bank}` : ""}
        {p.status ? ` · ${p.status}` : ""}
      </p>
      {p.reason && (
        <p className="nav-small">
          {t.reason}: {p.reason}
        </p>
      )}
      <p className="nav-small adm-mono">
        {p.requestId ? `${t.code}: ${p.requestId} · ` : ""}
        {p.fileName ? `${p.fileName} · ${size(p.fileSize)}` : t.noFile}
        {p.context ? ` · ${JSON.stringify(p.context)}` : ""}
      </p>
      <div className="adm-row">
        {p.hasFile ? (
          <button className="nav-secondary" onClick={() => download.mutate()}>
            {t.download}
          </button>
        ) : (
          p.purged && <span className="nav-small">{t.gone}</span>
        )}
        <label className="nav-field">
          {t.note}
          <input value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
        </label>
        <button className="nav-secondary" onClick={() => save.mutate({ note })}>
          {t.save}
        </button>
        <button className="nav-primary" onClick={() => save.mutate({ resolved: !p.resolved })}>
          {p.resolved ? t.reopen : t.resolve}
        </button>
      </div>
      <FormError error={save.error || download.error} />
    </li>
  );
}

/** Failed statement uploads with the file itself and the context, to find out later what was wrong with them. */
export function ProblemsTab() {
  const [resolved, setResolved] = useState(false);
  const list = useQuery({
    queryKey: ["admin", "problems", resolved],
    queryFn: () => crmApi.problems(resolved),
  });
  return (
    <Panel title={rolesRu.admin.tabs.problems}>
      <p className="nav-small">{t.hint}</p>
      <button className="nav-text-button" onClick={() => setResolved((v) => !v)}>
        {resolved ? t.showOpen : t.showResolved}
      </button>
      {list.data?.length === 0 && <p className="nav-small">{t.empty}</p>}
      <ul className="adm-problems">
        {(list.data ?? []).map((p) => (
          <Row key={p.id} p={p} />
        ))}
      </ul>
      <FormError error={list.error} />
    </Panel>
  );
}
