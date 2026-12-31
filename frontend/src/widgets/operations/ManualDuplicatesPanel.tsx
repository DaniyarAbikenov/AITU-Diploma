import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { ManualDuplicate } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { moneyIn } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { useWrite } from "@/shared/ui/hooks";

/** A spending typed in by hand and the same one from a statement: the person says whether it is one spending. */
export function ManualDuplicatesPanel({ notify }: { notify: (m: string) => void }) {
  const pairs = useQuery(q.manualDuplicates);
  const all = useQuery({ ...q.transactions, enabled: !!pairs.data?.length });
  const confirm = useWrite(
    (p: ManualDuplicate) => api.confirmManualDuplicate(p),
    () => notify(ru.crud.saved),
  );
  const dismiss = useWrite(
    (p: ManualDuplicate) => api.dismissManualDuplicate(p),
    () => notify(ru.crud.saved),
  );
  if (!pairs.data?.length) return null;
  const byId = new Map((all.data ?? []).map((x) => [x.id, x]));
  const label = (id: string) => {
    const x = byId.get(id);
    return x ? `${x.date} · ${x.merchant} · ${moneyIn(Math.abs(x.amount), x.currency)}` : id;
  };
  const busy = confirm.isPending || dismiss.isPending;
  return (
    <Panel title={ru.dep.dupTitle}>
      <p className="nav-small">{ru.dep.dupText}</p>
      <div className="nav-live-list">
        {pairs.data.map((p) => (
          <div key={`${p.manualId}-${p.importedId}`} className="nav-live-row">
            <div>
              <div>
                <span className="nav-small">{ru.dep.dupManual}</span> {label(p.manualId)}
              </div>
              <div>
                <span className="nav-small">{ru.dep.dupImported}</span> {label(p.importedId)}
              </div>
            </div>
            <button className="nav-secondary" disabled={busy} onClick={() => confirm.mutate(p)}>
              {ru.dep.dupYes}
            </button>
            <button className="nav-secondary" disabled={busy} onClick={() => dismiss.mutate(p)}>
              {ru.dep.dupNo}
            </button>
          </div>
        ))}
      </div>
      <FormError error={confirm.error ?? dismiss.error} />
    </Panel>
  );
}
