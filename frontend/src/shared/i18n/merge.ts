import type { PartialDict } from "./ru";

const isObj = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === "object" && !Array.isArray(v);

/** Merges dictionary parts key by key, so two parts can add strings to the same section. Arrays and functions are replaced. */
export function mergeDict(base: PartialDict, extra: PartialDict): PartialDict {
  const out: Record<string, unknown> = { ...base };
  for (const [k, v] of Object.entries(extra)) {
    const cur = out[k];
    out[k] = isObj(cur) && isObj(v) ? mergeDict(cur as PartialDict, v as PartialDict) : v;
  }
  return out as PartialDict;
}
