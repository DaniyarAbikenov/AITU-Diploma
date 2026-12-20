import { Undo2, X } from "lucide-react";
import type { Decision } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { money } from "@/shared/model/model";
import { inTenge, isForeign } from "@/shared/lib/plan-currency";
import { IconAction } from "@/shared/ui/IconAction";

const t = ru.live.calendar;

const p = ru.crud.payments;

type Decidable = { confirmed: boolean; rejected?: boolean; detected?: boolean };

/** Only what the statement import found, or was left undecided, goes through a decision. What the user entered is confirmed at once. */
const proposed = (r: Decidable) => !!r.detected || !r.confirmed || !!r.rejected;

const status = (r: Decidable) => (r.rejected ? "rejected" : r.confirmed ? "confirmed" : "pending");

export function DecisionPill({
  r,
  labels,
}: {
  r: Decidable;
  labels?: { pending: string; confirmed: string };
}) {
  if (!proposed(r)) return null;
  const s = status(r);
  return (
    <span className={`nav-pill ${s === "confirmed" ? "ok" : s === "rejected" ? "off" : "warn"}`}>
      {s === "rejected" ? t[s] : (labels ?? t)[s]}
    </span>
  );
}

const waitsForDecision = (r: Decidable) => !!r.detected && !r.confirmed && !r.rejected;

/** "Found in a statement": said once above the list, for all the proposals in it. */
export function FoundNote({ rows, hint }: { rows: Decidable[]; hint: (n: number) => string }) {
  const n = rows.filter(waitsForDecision).length;
  return n ? <p className="nav-warning">{hint(n)}</p> : null;
}

/** Confirm and "not mine" exist only for proposals; the confirm stays a visible word, the rest are icons. */
export function DecisionButtons({
  r,
  busy,
  decide,
  c,
}: {
  r: Decidable;
  busy: boolean;
  decide: (d: Decision) => void;
  c: typeof ru.paymentIcons.obligation;
}) {
  if (!proposed(r)) return null;
  return (
    <>
      {!r.confirmed && !r.rejected && (
        <button
          className="nav-primary"
          title={c.confirmTip}
          disabled={busy}
          onClick={() => decide({ confirmed: true })}
        >
          {c.confirm}
        </button>
      )}
      {r.rejected ? (
        <IconAction
          icon={Undo2}
          label={ru.common.restore}
          tip={c.restoreTip}
          disabled={busy}
          onClick={() => decide({ rejected: false })}
        />
      ) : (
        <IconAction
          icon={X}
          label={c.reject}
          tip={c.rejectTip}
          disabled={busy}
          onClick={() => decide({ rejected: true })}
        />
      )}
    </>
  );
}

/** The tenge equivalent under an amount in another currency. */
export function InTenge({
  item,
  amount,
}: {
  item: { currency?: string; rate?: number };
  amount: number;
}) {
  if (!isForeign(item) || !item.rate) return null;
  return <span className="nav-small"> ≈ {money(Math.round(inTenge(item, amount)))}</span>;
}
