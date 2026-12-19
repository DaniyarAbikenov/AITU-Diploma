import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, type MerchantDefault } from "@/api/admin";
import { FormError } from "@/components/navigator/live/forms";
import { Panel } from "@/components/navigator/shared";
import { Select } from "@/components/ui/select";
import { rolesRu } from "@/i18n/ru-admin";

const t = rolesRu.admin.merch;
const KEY = ["admin", "merchant-defaults"];

/** Merchants where many people change the default category, and the administrator's decision for each. */
export function MerchantDefaultsTab() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<"open" | "decided">("open");
  const list = useQuery({
    queryKey: [...KEY, status],
    queryFn: () => adminApi.merchantDefaults(status),
  });
  const done = { onSuccess: () => qc.invalidateQueries({ queryKey: KEY }) };
  const decide = useMutation({
    mutationFn: (v: { key: string; categoryId: string | null }) =>
      adminApi.decideMerchant(v.key, v.categoryId),
    ...done,
  });
  const revoke = useMutation({ mutationFn: adminApi.revokeMerchant, ...done });
  const rows = list.data ?? [];
  return (
    <Panel title={t.hint}>
      <div className="adm-tabs" role="tablist">
        {(["open", "decided"] as const).map((k) => (
          <button
            key={k}
            role="tab"
            aria-selected={status === k}
            className="nav-secondary"
            onClick={() => setStatus(k)}
          >
            {t[k]}
          </button>
        ))}
      </div>
      <FormError error={list.error ?? decide.error ?? revoke.error} />
      {list.isSuccess && rows.length === 0 && (
        <p className="nav-small">{status === "open" ? t.emptyOpen : t.emptyDecided}</p>
      )}
      <ul className="adm-features">
        {rows.map((m) => (
          <Row
            key={m.key}
            m={m}
            busy={decide.isPending || revoke.isPending}
            onDecide={(categoryId) => decide.mutate({ key: m.key, categoryId })}
            onRevoke={() => revoke.mutate(m.key)}
          />
        ))}
      </ul>
    </Panel>
  );
}

function Row({
  m,
  busy,
  onDecide,
  onRevoke,
}: {
  m: MerchantDefault;
  busy: boolean;
  onDecide: (categoryId: string | null) => void;
  onRevoke: () => void;
}) {
  const others = m.choices.filter((c) => c.categoryId !== m.defaultId);
  const [pick, setPick] = useState(others[0]?.categoryId ?? "");
  return (
    <li>
      <div>
        <strong>{m.key}</strong>
        <p className="nav-small">
          {t.default}: {m.defaultName} ({t.by[m.defaultFrom]}). {t.people(m.people, m.disagree)},{" "}
          {t.share(m.disagreeShare)}
        </p>
        <p className="nav-small">{m.choices.map((c) => `${c.name}: ${c.people}`).join(" · ")}</p>
        {m.decision && <p className="nav-small">{m.decision === "set" ? t.set : t.kept}</p>}
      </div>
      <div className="adm-row">
        {m.decision ? (
          <button type="button" className="nav-secondary" disabled={busy} onClick={onRevoke}>
            {t.revoke}
          </button>
        ) : (
          <>
            <Select
              aria-label={t.choose}
              value={pick}
              onChange={(e) => setPick(e.target.value)}
            >
              {others.map((c) => (
                <option key={c.categoryId} value={c.categoryId}>
                  {c.name} ({c.people})
                </option>
              ))}
            </Select>
            <button
              type="button"
              disabled={busy || !pick}
              onClick={() => onDecide(pick)}
            >
              {t.choose}
            </button>
            <button type="button" className="nav-secondary" disabled={busy} onClick={() => onDecide(null)}>
              {t.keep}
            </button>
          </>
        )}
      </div>
    </li>
  );
}
