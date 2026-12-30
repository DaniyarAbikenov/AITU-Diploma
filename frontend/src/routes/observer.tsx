import { createFileRoute, redirect } from "@tanstack/react-router";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { adminApi } from "@/shared/api/admin";
import { PublicFrame } from "@/widgets/shell";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { rolesRu } from "@/shared/i18n/ru-admin";
import { formatMoney } from "@/shared/lib/format";
import { sessionReady, signOut } from "@/shared/lib/auth";
import "@/pages/admin/admin.css";
import { ru } from "@/shared/i18n/ru";
import { NOINDEX } from "@/shared/lib/seo";

const t = rolesRu.observer;

export const Route = createFileRoute("/observer")({
  head: () => ({ meta: [{ title: ru.titles.observer }, NOINDEX] }),
  beforeLoad: async () => {
    if (typeof window !== "undefined" && !(await sessionReady())) throw redirect({ to: "/login" });
  },
  component: Observer,
});

function Tx({ id }: { id: string }) {
  const tx = useQuery({ queryKey: ["shared", id], queryFn: () => adminApi.sharedTransactions(id) });
  if (tx.data?.length === 0) return <p className="nav-small">{t.noTx}</p>;
  return (
    <ul className="adm-list">
      {(tx.data ?? []).map((x) => (
        <li key={x.id}>
          {x.date} · {x.merchant} · {formatMoney(x.amount)}
        </li>
      ))}
      <FormError error={tx.error} />
    </ul>
  );
}

function Observer() {
  const shared = useQuery({ queryKey: ["shared"], queryFn: adminApi.sharedAccounts });
  const [open, setOpen] = useState<string | null>(null);
  return (
    <PublicFrame
      actions={
        <button
          className="nav-text-button"
          onClick={async () => {
            await signOut();
            window.location.href = "/";
          }}
        >
          Выйти
        </button>
      }
    >
      <div className="adm-wrap">
        <Panel title={t.title}>
          {shared.data?.length === 0 && <p className="nav-small">{t.empty}</p>}
          {(shared.data ?? []).map((s) => (
            <div key={s.shareId}>
              <p>
                <strong>{s.ownerName}</strong> · {s.account.bank} · {s.account.name} ·{" "}
                {formatMoney(s.account.balance)}{" "}
                <button
                  className="nav-text-button"
                  onClick={() => setOpen(open === s.account.id ? null : s.account.id)}
                >
                  {open === s.account.id ? t.hide : t.open}
                </button>
              </p>
              {open === s.account.id && <Tx id={s.account.id} />}
            </div>
          ))}
          <FormError error={shared.error} />
        </Panel>
      </div>
    </PublicFrame>
  );
}
