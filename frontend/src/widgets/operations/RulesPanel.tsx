import { useQuery } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { Loading } from "@/shared/ui/kit";

const t = ru.tools;

export function RulesPanel({ notify, bare }: { notify: (m: string) => void; bare?: boolean }) {
  const rules = useQuery(q.rules);
  const cats = useQuery(q.categories);
  const del = useWrite(
    (id: string) => api.deleteRule(id),
    () => notify(ru.crud.deleted),
  );
  const name = (id: string) => cats.data?.find((c) => c.id === id)?.name ?? id;
  return (
    <Panel anchor="rules" title={t.rulesTitle} bare={bare}>
      {rules.isPending ? (
        <Loading rows={2} h={44} />
      ) : !rules.data?.length ? (
        <Missing>{t.rulesEmpty}</Missing>
      ) : (
        <div className="nav-live-list">
          {rules.data.map((r) => (
            <div className="nav-live-row" key={r.id}>
              <div>
                <strong>{r.merchant}</strong>
                <p className="nav-small">
                  → {name(r.categoryId)}
                  {r.kind ? ` · ${ru.txKind[r.kind]}` : ""}
                </p>
              </div>
              <button
                className="nav-text-button"
                aria-label={`${t.ruleDelete}: ${r.merchant}`}
                disabled={del.isPending}
                onClick={async () =>
                  (await confirmed(t.ruleDeleteConfirm(r.merchant))) && del.mutate(r.id)
                }
              >
                <Trash2 size={16} /> {ru.common.delete}
              </button>
            </div>
          ))}
        </div>
      )}
      <FormError error={del.error} />
    </Panel>
  );
}
