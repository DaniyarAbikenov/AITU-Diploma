/**
 * Calculation log (development only): the tree of steps a number was computed by, from `GET /explain/{id}?log=1`.
 * The server answers with it only outside production; here the tab and the switch exist only outside production too.
 */
import { isProduction } from "./env";

export interface CalcLogInput {
  value: unknown;
  source: string;
}
export interface CalcLogStep {
  name: string;
  output?: unknown;
  inputs?: Record<string, CalcLogInput>;
  source?: string;
  rules?: string[];
  fx?: Record<string, number | null>;
  note?: string;
  ms?: number;
  steps?: CalcLogStep[];
}
export interface CalcLogTree {
  calcVersion: string;
  modelVersion: string;
  today: string;
  timezone: string;
  ms: number;
  steps: CalcLogStep[];
  [meta: string]: unknown;
}

const KEY = "navigator.devLogs";

/** Logs can be shown at all: never in a production build. */
export const devLogsAllowed = () => !isProduction();

export function devLogsOn(): boolean {
  if (!devLogsAllowed() || typeof window === "undefined") return false;
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function setDevLogs(on: boolean): void {
  try {
    if (on) localStorage.setItem(KEY, "1");
    else localStorage.removeItem(KEY);
  } catch {
    /* private mode: the switch just does not stick */
  }
}

export function valueText(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "string") return v;
  return JSON.stringify(v);
}

function stepLines(s: CalcLogStep, depth: number, out: string[]): void {
  const pad = "  ".repeat(depth);
  const head = [`${pad}- ${s.name}`];
  if (s.output !== undefined) head.push(`= ${valueText(s.output)}`);
  if (s.source) head.push(`[${s.source}]`);
  if (s.ms !== undefined) head.push(`(${s.ms} мс)`);
  out.push(head.join(" "));
  if (s.note) out.push(`${pad}    # ${s.note}`);
  for (const [k, v] of Object.entries(s.inputs ?? {}))
    out.push(`${pad}    ${k}: ${valueText(v.value)} [${v.source}]`);
  for (const r of s.rules ?? []) out.push(`${pad}    правило: ${r}`);
  for (const [c, r] of Object.entries(s.fx ?? {})) out.push(`${pad}    курс ${c}: ${valueText(r)}`);
  for (const c of s.steps ?? []) stepLines(c, depth + 1, out);
}

/** The whole log as plain text, for «Скопировать как текст». */
export function logToText(log: CalcLogTree): string {
  const out = [
    `Лог расчёта · сегодня ${log.today} (${log.timezone}) · расчёт ${log.calcVersion} · модель ${log.modelVersion} · ${log.ms} мс`,
  ];
  for (const s of log.steps) stepLines(s, 0, out);
  return out.join("\n");
}
