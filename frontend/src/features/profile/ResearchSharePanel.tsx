import { localeOf } from "@/shared/i18n/lang";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { ResearchRow } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";

const t = ru.research;
const CATEGORIES: Record<string, string> = {
  food: "еда",
  cafe: "кафе",
  transport: "транспорт",
  housing: "жильё",
  health: "здоровье",
  education: "образование",
  shopping: "покупки",
  subscriptions: "подписки",
  leisure: "досуг",
  other: "прочее",
};
const asked = (userId: string) => `fln-research-asked.${userId}`;

const pct = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)} %`);

/** One passed-on month as the person reads it: the same numbers that are stored, nothing else. */
export function RowTable({ row }: { row: ResearchRow }) {
  const shares = Object.entries(row.shares)
    .sort((a, b) => b[1] - a[1])
    .map(([c, v]) => `${CATEGORIES[c] ?? c} ${v}`)
    .join(", ");
  const lines: [string, string][] = [
    [t.month, row.month],
    [t.income, /\d/.test(row.incomeBand) ? `${row.incomeBand} ${t.thousand}` : row.incomeBand],
    [t.ratio, row.spendPct == null ? "—" : `около ${row.spendPct} %`],
    [t.shares, shares || "—"],
    [t.miss, pct(row.err30)],
    [t.banks, String(row.banks)],
  ];
  return (
    <table className="nav-table">
      <tbody>
        {lines.map(([k, v]) => (
          <tr key={k}>
            <td>{k}</td>
            <td>{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Preview({
  onAgree,
  onLater,
  busy,
}: {
  onAgree: () => void;
  onLater: () => void;
  busy: boolean;
}) {
  const preview = useQuery(q.researchPreview);
  const row = preview.data?.row;
  return (
    <div>
      <p className="nav-small">{row ? t.sub : t.noRow}</p>
      {row && <RowTable row={row} />}
      <p className="nav-small">{t.never}</p>
      <ul className="nav-small">
        {t.neverList.map((x) => (
          <li key={x}>{x}</li>
        ))}
      </ul>
      <p className="nav-small">
        <a href="/privacy">{t.policy}</a>
      </p>
      <div className="nav-actions">
        <button className="nav-primary" disabled={busy} onClick={onAgree}>
          {t.agree}
        </button>
        <button className="nav-secondary" onClick={onLater}>
          {t.later}
        </button>
      </div>
    </div>
  );
}

/**
 * Sharing monthly numbers for the forecast model. Off by default. `invite` is the one-time question after the first
 * statement: two equal buttons, and "no" is remembered in this browser so it is not asked again. In the profile the
 * same block is the switch, what was passed on, and the withdrawal.
 */
export function ResearchSharePanel({ invite = false }: { invite?: boolean }) {
  const qc = useQueryClient();
  const session = useSession();
  const status = useQuery(q.researchStatus);
  const [open, setOpen] = useState(false);
  const [list, setList] = useState(false);
  const [gone, setGone] = useState<number | null>(null);
  const userId = session?.user.id ?? "";
  const [declined, setDeclined] = useState(() => {
    try {
      return !!userId && localStorage.getItem(asked(userId)) === "1";
    } catch {
      return true;
    }
  });
  const rows = useQuery({ ...q.researchRows, enabled: list });
  const refresh = () => qc.invalidateQueries({ queryKey: ["research"] });
  const agree = useMutation({
    mutationFn: api.researchAgree,
    onSuccess: () => {
      setOpen(false);
      setGone(null);
      return refresh();
    },
  });
  const withdraw = useMutation({
    mutationFn: api.researchWithdraw,
    onSuccess: (r) => {
      setGone(r.deleted);
      setList(false);
      return refresh();
    },
  });
  const download = useMutation({
    mutationFn: async () => {
      const data = (await api.researchRows()).rows;
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      Object.assign(document.createElement("a"), {
        href: url,
        download: "research-share.json",
      }).click();
      URL.revokeObjectURL(url);
    },
  });
  const s = status.data;
  if (!s || !s.available || session?.back) return null;
  const later = () => {
    try {
      if (userId) localStorage.setItem(asked(userId), "1");
    } catch {
      /* nowhere to remember: it will be asked once more */
    }
    setDeclined(true);
    setOpen(false);
  };

  if (!s.on) {
    if (invite && (declined || gone != null)) return null;
    return (
      <div className="nav-panel-inner" role="group" aria-label={t.title}>
        <p>{invite ? t.askTitle : t.title}</p>
        <p className="nav-small">{t.askText}</p>
        {gone != null && (
          <p className="nav-small" role="status">
            {t.done(gone)}
          </p>
        )}
        {open ? (
          <Preview
            onAgree={() => agree.mutate()}
            onLater={() => (invite ? later() : setOpen(false))}
            busy={agree.isPending}
          />
        ) : (
          <div className="nav-actions">
            <button className="nav-secondary" onClick={() => setOpen(true)}>
              {t.show}
            </button>
            {invite && (
              <button className="nav-secondary" onClick={later}>
                {t.no}
              </button>
            )}
          </div>
        )}
        {invite && !open && <p className="nav-small">{t.same}</p>}
        <FormError error={agree.error} />
      </div>
    );
  }

  return (
    <div className="nav-panel-inner" role="group" aria-label={t.title}>
      <p>{t.title}</p>
      <p className="nav-small">
        {s.consentAt ? t.consentFrom(new Date(s.consentAt).toLocaleDateString(localeOf())) : ""}
      </p>
      <p className="nav-small">
        {t.sent}: {s.months}
        {s.lastAt ? ` · ${t.last}: ${new Date(s.lastAt).toLocaleDateString(localeOf())}` : ""}
      </p>
      <div className="nav-actions">
        <button className="nav-secondary" onClick={() => setList((v) => !v)}>
          {t.showAll}
        </button>
        <button
          className="nav-secondary"
          disabled={download.isPending}
          onClick={() => download.mutate()}
        >
          {t.download}
        </button>
        <button
          className="nav-secondary nav-danger"
          disabled={withdraw.isPending}
          onClick={async () => (await confirmed(t.withdrawConfirm)) && withdraw.mutate()}
        >
          {t.withdraw}
        </button>
      </div>
      <p className="nav-small">{t.withdrawText}</p>
      {list &&
        rows.data?.rows.map((r) => (
          <div key={r.month}>
            <RowTable row={r} />
          </div>
        ))}
      <FormError error={withdraw.error || download.error} />
    </div>
  );
}
