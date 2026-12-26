import type { CustomReport } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";

const t = ru.customReport;
const MONTHS = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];

/** «сен 2026» for a month bucket, «21 сен» for the week that starts on that Monday. */
export function bucketLabel(bucket: string, split: "month" | "week"): string {
  const [y, m, d] = bucket.split("-").map(Number);
  return split === "month" ? `${MONTHS[m - 1]} ${y}` : `${d} ${MONTHS[m - 1]}`;
}

export const reportTitle = (d: Pick<CustomReport, "measure" | "group">) =>
  `${t.measureName[d.measure]} ${t.groupName[d.group]}`;

const cell = (v: string | number) => {
  const s = String(v);
  return /[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

/** The table as CSV with «;» (what a Russian-locale spreadsheet opens as columns). */
export function reportCsv(d: CustomReport): string {
  const head = [t.name, ...d.buckets.map((b) => bucketLabel(b, d.split)), t.total];
  const lines = [
    head,
    ...d.rows.map((r) => [r.name, ...r.values, r.total]),
    [t.all, ...d.totals, d.total],
  ];
  return "\uFEFF" + lines.map((l) => l.map(cell).join(";")).join("\n");
}
