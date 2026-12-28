import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftRight } from "lucide-react";
import { q } from "@/shared/api/client";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { MoneyInput } from "@/shared/ui/money-input";
import { ru } from "@/shared/i18n/ru";
import { convert, formatDay, rateMap } from "@/shared/lib/navigator-live";
import { pickedCurrencies, RATE_WIDGET_KEY, togglePicked } from "@/shared/lib/rate-widget";
import { moneyIn } from "@/shared/model/model";
import { Select } from "@/shared/ui/select";

const t = ru.fx;

function readPicked(): string[] {
  try {
    return pickedCurrencies(window.localStorage.getItem(RATE_WIDGET_KEY));
  } catch {
    return pickedCurrencies(null);
  }
}

/**
 * The exchange rate in the corner (it replaced the «Цены и курс» view, SoT-018): official NBK rates of the currencies
 * the user picked; a click opens a calculator. The rates and their dates come from the server (services/fx); the
 * calculator is the same converter the view had.
 */
export function RateWidget({
  dialog,
}: {
  /** Only the calculator window, opened from elsewhere (the account menu on a narrow screen). */
  dialog?: { open: boolean; onOpenChange: (open: boolean) => void };
}) {
  const rates = useQuery(q.rates);
  const [picked, setPicked] = useState<string[]>(readPicked);
  const [openCurrency, setOpen] = useState<string | null>(null);
  useEffect(() => {
    try {
      window.localStorage.setItem(RATE_WIDGET_KEY, JSON.stringify(picked));
    } catch {
      /* private mode: the pick lives until the page closes */
    }
  }, [picked]);
  const list = rates.data?.rates ?? [];
  const shown = list.filter((r) => picked.includes(r.currency));
  if (!list.length) return null;
  const open = dialog ? (dialog.open ? (shown[0] ?? list[0]).currency : null) : openCurrency;
  const close = () => (dialog ? dialog.onOpenChange(false) : setOpen(null));
  return (
    <>
      {dialog ? null : shown.length ? (
        <button
          type="button"
          className="nav-rate-widget nav-rate-line"
          aria-label={t.calculatorLabel}
          title={t.calculatorLabel}
          onClick={() => setOpen(shown[0].currency)}
        >
          {shown.map((r, i) => (
            <span key={r.currency} className="nav-rate-item">
              {i > 0 && <span aria-hidden="true"> · </span>}
              <strong>{r.currency}</strong> {r.stale && <span aria-label={t.stale}>~</span>}
              {String(r.rate).replace(".", ",")}
            </span>
          ))}
          <ArrowLeftRight size={15} aria-hidden="true" />
        </button>
      ) : (
        <button
          type="button"
          className="nav-rate-widget nav-rate-icon"
          aria-label={t.calculatorLabel}
          title={t.calculatorLabel}
          onClick={() => setOpen(list[0].currency)}
        >
          <ArrowLeftRight size={18} aria-hidden="true" />
        </button>
      )}
      <Dialog open={open !== null} onOpenChange={(o) => !o && close()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.calculatorTitle}</DialogTitle>
            <DialogDescription>{t.calculatorLead}</DialogDescription>
          </DialogHeader>
          {open && <Calculator key={open} from={open} />}
          <fieldset className="nav-rate-pick">
            <legend>{t.widgetChoose}</legend>
            {list.map((r) => (
              <label key={r.currency} className="nav-checkbox">
                <input
                  type="checkbox"
                  checked={picked.includes(r.currency)}
                  onChange={() => setPicked((p) => togglePicked(p, r.currency))}
                />
                {t.rateLine(r.currency, String(r.rate).replace(".", ","), formatDay(r.rateDate))}
                {r.stale && <small className="nav-pill warn">{t.stale}</small>}
              </label>
            ))}
          </fieldset>
        </DialogContent>
      </Dialog>
    </>
  );
}

function Calculator({ from: start }: { from: string }) {
  const rates = useQuery(q.rates);
  const currencies = ["KZT", ...(rates.data?.rates ?? []).map((r) => r.currency)];
  const [amount, setAmount] = useState("100"),
    [from, setFrom] = useState(start),
    [to, setTo] = useState("KZT");
  const result = convert(Number(amount) || 0, from, to, rateMap(rates.data?.rates));
  return (
    <div className="nav-form">
      <label className="nav-field">
        {t.amount}
        <MoneyInput min={0} step={0.01} value={amount} onValueChange={(v) => setAmount(v)} />
      </label>
      <label className="nav-field">
        {t.from}
        <Select value={from} onChange={(e) => setFrom(e.target.value)}>
          {currencies.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </Select>
      </label>
      <label className="nav-field">
        {t.to}
        <Select value={to} onChange={(e) => setTo(e.target.value)}>
          {currencies.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </Select>
      </label>
      <button
        type="button"
        className="nav-text-button"
        onClick={() => {
          setFrom(to);
          setTo(from);
        }}
      >
        {t.swap}
      </button>
      <p className="nav-large" role="status">
        {result === null ? t.noRate : t.result(moneyIn(result, to))}
      </p>
    </div>
  );
}
