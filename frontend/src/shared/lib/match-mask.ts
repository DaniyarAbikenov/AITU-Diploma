/** Masks of operations, the same rules as backend app/services/matching.py: searched anywhere in the description,
 * case-insensitive, `*` stands for any text. */
export const MASK_MIN = 3;

export const normalizeText = (s: string) =>
  s.normalize("NFKC").toLowerCase().replace(/ё/g, "е").split(/\s+/).filter(Boolean).join(" ");

const parts = (mask: string) => mask.split("*").map(normalizeText).filter(Boolean);

export const maskTooShort = (mask: string) =>
  (
    parts(mask)
      .join("")
      .match(/[\p{L}\p{N}]/gu) ?? []
  ).length < MASK_MIN;

export function matchesMask(mask: string, text: string) {
  const t = normalizeText(text);
  let pos = 0;
  for (const p of parts(mask)) {
    const at = t.indexOf(p, pos);
    if (at < 0) return false;
    pos = at + p.length;
  }
  return true;
}
