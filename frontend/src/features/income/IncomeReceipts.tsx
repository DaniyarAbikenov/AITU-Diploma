import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { IncomeSource } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { formatDay } from "@/shared/lib/navigator-live";
import { moneyIn } from "@/shared/model/model";
import { FormError, Shell } from "@/features/forms";
import { addDays } from "@/shared/lib/safe-to-spend";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { Loading } from "@/shared/ui/kit";

const t = ru.receipts;
const PAGE = 20,
  MAX = 100,
  FAR_DAYS = 10; // without a range of days: an operation further from the date is probably another payout

/** The days an operation may be the payout of `period` (as the server matches, sts.payout_window). */
export function payoutWindow(period: string, dayFrom?: number | null): [string, string] {
  if (!period) return ["", ""];
  if (!dayFrom) return [addDays(period, -FAR_DAYS), addDays(period, FAR_DAYS)];
  const [y, m, d] = period.split("-").map(Number) as [number, number, number];
  const month = dayFrom > d ? m - 1 : m;
  const length = new Date(Date.UTC(y, month, 0)).getUTCDate();
  const first = new Date(Date.UTC(y, month - 1, Math.min(dayFrom, length)));
  return [first.toISOString().slice(0, 10), period];
}

/** Income operations that already happened: pick the one that is this payout. Nothing new is booked. */
export function PickReceipt({
  incomeId,
  period,
  onPicked,
}: {
  incomeId: string;
  /** The payout date the operation answers; empty = the one closest to the operation. */
  period?: string;
  onPicked: (linked: boolean) => void;
}) {
  const [search, setSearch] = useState(""),
    [query, setQuery] = useState(""),
    [limit, setLimit] = useState(PAGE);
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search.trim());
      setLimit(PAGE);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);
  const sources = useQuery(q.income);
  const [first, last] = payoutWindow(
    period ?? "",
    sources.data?.find((x) => x.id === incomeId)?.dayFrom,
  );
  const list = useQuery(q.receiptCandidates(incomeId, query, limit));
  const pick = useWrite(
    ({ tx, linked }: { tx: string; linked: boolean }) =>
      linked ? api.unlinkReceipt(incomeId, tx) : api.pickReceipt(incomeId, tx, period),
    () => undefined,
  );
  return (
    <>
      <label className="nav-field">
        {t.search}
        <input
          type="search"
          value={search}
          maxLength={200}
          placeholder={ru.match.searchHint}
          onChange={(e) => setSearch(e.target.value)}
        />
      </label>
      <FormError error={list.error || pick.error} />
      {list.isPending ? (
        <Loading rows={2} h={44} />
      ) : !list.data?.items.length ? (
        !list.isError && <p className="nav-small">{query ? t.empty : t.none}</p>
      ) : (
        <>
          <p className="nav-small">{ru.match.found(list.data.total)}</p>
          <ul className="nav-pick-list">
            {list.data.items.map((x) => (
              <li key={x.transactionId}>
                <strong>{x.merchant}</strong>
                <p className="nav-small">
                  {formatDate(x.date)} · +{moneyIn(x.amount, x.currency)}
                  {x.linked && ` · ${t.mine}`}
                  {x.linkedTo && ` · ${t.taken(x.linkedTo)}`}
                </p>
                <div className="nav-actions">
                  <button
                    type="button"
                    className={x.linked ? "nav-text-button" : "nav-secondary"}
                    disabled={pick.isPending}
                    onClick={async () =>
                      (x.linked ||
                        !period ||
                        (x.date >= first && x.date <= last) ||
                        (await confirmed(t.farDate(formatDay(x.date), formatDay(period))))) &&
                      pick.mutate(
                        { tx: x.transactionId, linked: !!x.linked },
                        { onSuccess: () => onPicked(!x.linked) },
                      )
                    }
                  >
                    {x.linked ? ru.match.unlink : x.linkedTo ? ru.match.move : t.pick}
                  </button>
                </div>
              </li>
            ))}
          </ul>
          {list.data.total > list.data.items.length && limit < MAX && (
            <button
              type="button"
              className="nav-text-button"
              onClick={() => setLimit(limit + PAGE)}
            >
              {ru.match.showMore}
            </button>
          )}
        </>
      )}
    </>
  );
}

/** One line per linked operation: when and how much actually arrived for which payout. */
export function ReceiptLines({
  source,
  notify,
  max,
}: {
  source: IncomeSource;
  notify?: (m: string) => void;
  max?: number;
}) {
  const unlink = useWrite(
    (tx: string) => api.unlinkReceipt(source.id, tx),
    () => notify?.(t.unlinked),
  );
  const rows = (source.receipts ?? []).slice(0, max);
  if (!rows.length) return null;
  return (
    <>
      {rows.map((r) => (
        <p className="nav-small" key={r.transactionId}>
          {t.line(
            formatDay(r.period),
            formatDate(r.date),
            moneyIn(r.amount, r.currency),
            r.merchant,
          )}
          {notify && (
            <>
              {" "}
              <button
                type="button"
                className="nav-text-button"
                disabled={unlink.isPending}
                onClick={() => unlink.mutate(r.transactionId)}
              >
                {ru.match.unlink}
              </button>
            </>
          )}
        </p>
      ))}
      <FormError error={unlink.error} />
    </>
  );
}

/** Calendar / Profile: the operations that were this payout, and picking more. */
export function ReceiptsDialog({
  source,
  onClose,
  notify,
}: {
  source: IncomeSource | null;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  return (
    <Shell open={!!source} title={t.title(source?.name ?? "")} hint={t.hint} onClose={onClose}>
      {source && (
        <div className="nav-form">
          {source.receipts?.length ? (
            <div>
              <h3>{t.linked}</h3>
              <ReceiptLines source={source} notify={notify} />
            </div>
          ) : null}
          <PickReceipt
            incomeId={source.id}
            onPicked={(linked) => notify(linked ? t.picked : t.unlinked)}
          />
        </div>
      )}
    </Shell>
  );
}
