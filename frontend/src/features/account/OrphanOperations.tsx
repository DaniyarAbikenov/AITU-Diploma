import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link2 } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { Account } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { accountLabel } from "@/entities/account/account-label";
import { FormError } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { Select } from "@/shared/ui/select";

const t = ru.accountDelete;

/**
 * Operations whose account was deleted and kept without one. They are history only: in no balance, so the limit and
 * the forecast do not move. Here the person gives them an account again (all at once, same currency).
 */
export function OrphanOperations({
  accounts,
  notify,
}: {
  accounts: Account[];
  notify: (m: string) => void;
}) {
  const orphans = useQuery(q.transactionsFor({ unassigned: true }));
  const rows = orphans.data ?? [];
  const currencies = [...new Set(rows.map((x) => x.currency))];
  const targets = accounts.filter((a) => currencies.every((c) => c === a.currency));
  const [to, setTo] = useState("");
  const target = targets.some((a) => a.id === to) ? to : (targets[0]?.id ?? "");
  const attach = useWrite(
    (id: string) => api.attachOperations(id),
    (r) => notify(t.attached(r.attached)),
  );
  if (!rows.length) return null;
  return (
    <section className="nav-orphans" aria-label={t.orphanTitle}>
      <h3>{t.orphanTitle}</h3>
      <p className="nav-small">{t.orphanText(rows.length)}</p>
      {targets.length ? (
        <div className="nav-actions">
          <label className="nav-field">
            {t.attachTo}
            <Select value={target} onChange={(e) => setTo(e.target.value)}>
              {targets.map((a) => (
                <option key={a.id} value={a.id}>
                  {accountLabel(a)}
                </option>
              ))}
            </Select>
          </label>
          <IconAction
            icon={Link2}
            variant="primary"
            label={t.attach}
            disabled={!target || attach.isPending}
            onClick={() => target && attach.mutate(target)}
          />
        </div>
      ) : (
        <p className="nav-small">{t.attachSame}</p>
      )}
      <FormError error={attach.error} />
    </section>
  );
}
