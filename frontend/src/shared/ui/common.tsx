import { useState, type ReactNode } from "react";
import { Info } from "lucide-react";
import type { Account } from "@/shared/api/types";
import {
  Dialog,
  DialogActions,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { formatMoney } from "@/shared/lib/format";
import { formatDay } from "@/shared/lib/navigator-live";
import { useFreshness } from "./freshness";

/** "Empty is not zero": explains why a number is missing and leads to the field that fixes it (FR-24/25). */
export function Missing({
  children,
  action,
  onAction,
}: {
  children: ReactNode;
  action?: string;
  onAction?: () => void;
}) {
  return (
    <div className="nav-note" role="note">
      <Info size={18} />
      <div>
        <p>{children}</p>
        {action && onAction && (
          <button className="nav-text-button" type="button" onClick={onAction}>
            {action}
          </button>
        )}
      </div>
    </div>
  );
}

/** One mark for the whole app, in the header: the data is out of date for today, and up to which date it is known. */
export function FreshnessBadge({ onUpdate }: { onUpdate: () => void }) {
  const { stale, through } = useFreshness();
  const [open, setOpen] = useState(false);
  if (!stale) return null;
  return (
    <>
      <button
        type="button"
        className="nav-pill warn nv-fresh"
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        {through ? ru.common.dataUntil(formatDay(through)) : ru.common.preliminary}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="navigator nav-dialog">
          <DialogHeader>
            <DialogTitle>{ru.common.freshnessTitle}</DialogTitle>
            <DialogDescription>
              {ru.common.preliminaryNote(through ? formatDay(through) : null)}
            </DialogDescription>
          </DialogHeader>
          <DialogActions>
            <button
              type="button"
              className="nav-primary"
              onClick={() => {
                setOpen(false);
                onUpdate();
              }}
            >
              {ru.common.updateBalances}
            </button>
          </DialogActions>
        </DialogContent>
      </Dialog>
    </>
  );
}

/** Tenge equivalent of a foreign-currency account with the rate date (and a stale mark when the feed is down). */
export function KztHint({ a }: { a: Account }) {
  if (a.currency === "KZT") return null;
  const kzt = a.currentBalanceKzt ?? a.balanceKzt;
  if (kzt == null || !a.rateDate) return <small className="nav-small">{ru.fx.noRate}</small>;
  return (
    <small className="nav-small">
      {ru.fx.approx(formatMoney(kzt), formatDay(a.rateDate))}
      {a.rateStale ? ` · ${ru.fx.stale}` : ""}
    </small>
  );
}
