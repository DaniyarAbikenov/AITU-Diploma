import type { NavTransaction } from "@/shared/lib/navigator";
import type { OpRow } from "@/entities/operation/OpList";
import { money, type Modal } from "@/shared/model/model";

export const demoOpRows = (rows: NavTransaction[], open: (m: Modal) => void): OpRow[] =>
  [...rows]
    .sort((a, b) => b.date.localeCompare(a.date))
    .map((t) => ({
      id: t.id,
      date: t.date,
      title: t.name,
      sub: t.category,
      amount: `${t.kind === "income" ? "+" : t.kind === "transfer" ? "" : "−"}${money(t.amount)}`,
      positive: t.kind === "income",
      onClick: () =>
        t.kind === "transfer"
          ? open({ type: "delete", entry: t })
          : open({ type: "transaction", entry: t }),
    }));
