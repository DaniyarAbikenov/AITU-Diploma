import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { Obligation } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { moneyIn } from "@/shared/model/model";
import { FormError, Shell } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";
import { LinkedPayments, MatchRules } from "./MatchRules";

const t = ru.match;
const PAGE = 20,
  MAX = 100;

/** Operations that already happened: pick the ones that pay this payment. */
function PickOperations({
  obligation: o,
  onMask,
  notify,
}: {
  obligation: Obligation;
  onMask: (text: string) => void;
  notify: (m: string) => void;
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
  const list = useQuery(q.paymentCandidates(o.id, query, limit));
  const pick = useWrite(
    ({ tx, linked }: { tx: string; linked: boolean }): Promise<unknown> =>
      linked ? api.decideMatch(o.id, tx, true) : api.pickPayment(o.id, tx),
    () => notify(ru.crud.saved),
  );
  return (
    <>
      <label className="nav-field">
        {t.search}
        <input
          type="search"
          value={search}
          maxLength={200}
          placeholder={t.searchHint}
          onChange={(e) => setSearch(e.target.value)}
        />
      </label>
      <FormError error={list.error || pick.error} />
      {list.isPending ? (
        <p className="nav-small">{ru.common.loading}</p>
      ) : !list.data?.items.length ? (
        !list.isError && <p className="nav-small">{query ? t.candidatesEmpty : t.noOperations}</p>
      ) : (
        <>
          <p className="nav-small">{t.found(list.data.total)}</p>
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {list.data.items.map((x) => (
              <li
                key={x.transactionId}
                style={{ borderTop: "1px solid var(--nv-line)", padding: "8px 0" }}
              >
                <strong>{x.merchant}</strong>
                <p className="nav-small" style={{ margin: 0 }}>
                  {formatDate(x.date)} · {moneyIn(Math.abs(x.amount), x.currency)}
                  {x.linked && ` · ${t.mine}`}
                  {x.linkedTo && ` · ${t.taken(x.linkedTo)}`}
                </p>
                <div className="nav-actions" style={{ marginTop: 4 }}>
                  <button
                    className={x.linked ? "nav-text-button" : "nav-secondary"}
                    disabled={pick.isPending}
                    onClick={() => pick.mutate({ tx: x.transactionId, linked: !!x.linked })}
                  >
                    {x.linked ? t.unlink : x.linkedTo ? t.move : t.pick}
                  </button>
                  <button className="nav-text-button" onClick={() => onMask(x.merchant)}>
                    {t.useAsMask}
                  </button>
                </div>
              </li>
            ))}
          </ul>
          {list.data.total > list.data.items.length && limit < MAX && (
            <button className="nav-text-button" onClick={() => setLimit(limit + PAGE)}>
              {t.showMore}
            </button>
          )}
        </>
      )}
    </>
  );
}

/** What pays this payment: past operations picked by hand or, alternatively, masks. */
export function LinkDialog({
  obligation,
  onClose,
  notify,
}: {
  obligation: Obligation | null;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const [byMask, setByMask] = useState(false),
    [mask, setMask] = useState("");
  return (
    <Shell
      open={!!obligation}
      title={t.title(obligation?.name ?? "")}
      hint={t.intro}
      onClose={onClose}
    >
      {obligation && (
        <div className="nav-form">
          <div className="nav-mode-switch" role="group" aria-label={t.open}>
            {[false, true].map((m) => (
              <button
                key={String(m)}
                type="button"
                className={byMask === m ? "active" : ""}
                aria-pressed={byMask === m}
                onClick={() => setByMask(m)}
              >
                {m ? t.byMask : t.byOperation}
              </button>
            ))}
          </div>
          {byMask ? (
            <div>
              <MatchRules obligation={obligation} initial={mask} notify={notify} />
              <h3>{t.payments}</h3>
              <LinkedPayments id={obligation.id} notify={notify} />
            </div>
          ) : (
            <div>
              <PickOperations
                obligation={obligation}
                notify={notify}
                onMask={(text) => {
                  setMask(text);
                  setByMask(true);
                }}
              />
            </div>
          )}
        </div>
      )}
    </Shell>
  );
}
