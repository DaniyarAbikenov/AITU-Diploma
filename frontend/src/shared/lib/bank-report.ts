import type { BankReport } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDate, formatMoney, formatPercent } from "./format";

const t = ru.report;
const esc = (v: string | number) => String(v).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const m = (n: number | null | undefined) => (n == null ? t.none : formatMoney(n));
const day = (iso: string) => formatDate(iso, true);

const row = (cells: (string | number)[], head = false) =>
  `<tr>${cells.map((c, i) => `<${head ? "th" : "td"}${i > 0 ? ' class="num"' : ""}>${esc(c)}</${head ? "th" : "td"}>`).join("")}</tr>`;
const table = (head: string[], rows: (string | number)[][]) =>
  rows.length
    ? `<table>${row(head, true)}${rows.map((r) => row(r)).join("")}</table>`
    : `<p class="note">${esc(t.noItems)}</p>`;
const total = (label: string, value: string) =>
  `<p class="total"><span>${esc(label)}</span><strong>${esc(value)}</strong></p>`;

/** The document handed to a bank: only the sections the user picked, the date of the data and the model that
 * estimated the resilience. Raw operations never get here. Self-contained, no scripts, printable to PDF. */
export function reportHtml(r: BankReport): string {
  const parts: string[] = [];
  if (r.resilience !== undefined) {
    parts.push(`<h2>${esc(t.sections.resilience)}</h2>`);
    if (r.resilience === null) parts.push(`<p class="note">${esc(t.noResilience)}</p>`);
    else {
      const x = r.resilience;
      parts.push(
        total(t.score, `${x.score} / 100`),
        ...(x.pShortfall == null
          ? []
          : x.pShortfallPlan == null
            ? [total(t.pShortfall, formatPercent(x.pShortfall))]
            : [
                total(t.pShortfallSpend, formatPercent(x.pShortfall)),
                total(t.pShortfallPlan, formatPercent(x.pShortfallPlan)),
              ]),
        total(t.runway, String(x.runwayMonths)),
        table(
          ["", ""],
          x.components.map((c) => [c.name, c.value]),
        ),
      );
    }
  }
  if (r.income) {
    parts.push(
      `<h2>${esc(t.sections.income)}</h2>`,
      table(
        [ru.incomeKind.label, ru.live.calendar.incomeAmount, ""],
        r.income.items.map((i) => [
          `${i.name} · ${ru.incomeKind[i.kind]}`,
          i.amountMin != null && i.amountMax != null
            ? `${m(i.amountMin)} – ${m(i.amountMax)}`
            : m(i.amount),
          t.day(i.dayOfMonth),
        ]),
      ),
      total(t.monthlyIncome, m(r.income.monthly)),
      total(t.monthlyIncomeLow, m(r.income.monthlyLow)),
    );
  }
  if (r.obligations) {
    parts.push(
      `<h2>${esc(t.sections.obligations)}</h2>`,
      table(
        ["", t.monthlyPayments, t.debtLeft],
        r.obligations.items.map((o) => [
          `${o.name} · ${ru.obligationKind[o.kind]}`,
          m(o.amount),
          o.debtLeft == null ? t.none : m(o.debtLeft),
        ]),
      ),
      total(t.monthlyPayments, m(r.obligations.monthly)),
      total(t.debtLeft, m(r.obligations.debtLeft)),
    );
  }
  if (r.capital) {
    const c = r.capital;
    parts.push(
      `<h2>${esc(t.sections.capital)}</h2>`,
      table(
        [t.accountsTotal, "", ""],
        c.accounts.map((a) => [
          `${a.bank} · ${a.name}`,
          m(a.balance),
          a.asOf ? day(a.asOf) : t.none,
        ]),
      ),
      table(
        [t.assetsTotal, ru.assets.value, ru.assets.valuedOn],
        c.assets.map((a) => [
          `${a.name} · ${ru.assets.kind[a.kind]}${a.encumbered && a.debt ? ` (${ru.assets.lien(m(a.debt))})` : ""}`,
          m(a.value),
          day(a.valuedOn),
        ]),
      ),
      total(t.accountsTotal, m(c.accountsTotal)),
      total(t.assetsTotal, m(c.assetsTotal)),
      total(t.liens, m(c.liens)),
      total(t.total, m(c.total)),
    );
  }
  return `<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>${esc(t.heading(r.name))}</title><style>
body{font:13px/1.45 system-ui,sans-serif;margin:24px;color:CanvasText;background:Canvas}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:22px 0 6px;border-bottom:1px solid GrayText;padding-bottom:3px}
table{width:100%;border-collapse:collapse;margin:6px 0}th,td{text-align:left;padding:4px 6px;border-bottom:1px solid GrayText}
th{font-weight:600}.num{text-align:right}.total{display:flex;justify-content:space-between;margin:3px 0}
.note,.meta{color:GrayText}.meta{margin:0 0 2px}
@media print{body{margin:12mm}h2{break-after:avoid}table,.total{break-inside:avoid}}
</style></head><body><h1>${esc(t.heading(r.name))}</h1>
<p class="meta">${esc(t.onDate(day(r.asOf)))} · ${esc(t.generated(day(r.generatedOn)))}</p>
<p class="meta">${esc(t.dataThrough(r.dataThrough ? day(r.dataThrough) : null))}</p>
${parts.join("\n")}
</body></html>`;
}
