import { useEffect, useRef, type InputHTMLAttributes } from "react";
import { ru } from "@/shared/i18n/ru";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "min" | "max" | "step"> & {
  min?: number;
  max?: number;
  /** 1 (the default) allows whole numbers only; a fraction or "any" allows decimals */
  step?: number | "any";
};

/** "12,5" and "12.5" are the same number; anything but digits, one separator and a leading minus is dropped. */
export function cleanNumber(raw: string, decimals: boolean, negative: boolean): string {
  let s = raw.replace(",", ".").replace(/[^\d.-]/g, "");
  const minus = negative && s.startsWith("-");
  s = s.replace(/-/g, "");
  if (decimals) {
    const dot = s.indexOf(".");
    if (dot >= 0) s = s.slice(0, dot + 1) + s.slice(dot + 1).replace(/\./g, "");
  } else {
    s = s.replace(/\./g, "");
  }
  return (minus ? "-" : "") + s;
}

/**
 * A number field instead of `<input type="number">`, which differs in every browser (spinner arrows, the mouse
 * wheel changing the value, letters let through in one browser and not in another). A plain text field with the
 * number pad on a phone: only digits are kept, a comma counts as the decimal point, min and max are checked by the
 * form like before. The form gets the number as typed ("12.5"), so `Number(f.get(name))` works unchanged.
 */
export function NumberInput({ min, max, step = 1, onChange, ...rest }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const decimals = step === "any" || !Number.isInteger(step);
  const negative = min === undefined || min < 0;
  const t = ru.common;

  const check = () => {
    const el = input.current;
    if (!el) return;
    const v = el.value.trim();
    const n = Number(v);
    el.setCustomValidity(
      !v || v === "-"
        ? v === "-"
          ? t.notANumber
          : ""
        : Number.isNaN(n)
          ? t.notANumber
          : min !== undefined && n < min
            ? t.minValue(String(min))
            : max !== undefined && n > max
              ? t.maxValue(String(max))
              : "",
    );
  };
  useEffect(check);

  return (
    <input
      {...rest}
      ref={input}
      type="text"
      inputMode={decimals ? "decimal" : "numeric"}
      autoComplete="off"
      onChange={(e) => {
        const clean = cleanNumber(e.target.value, decimals, negative);
        if (clean !== e.target.value) e.target.value = clean;
        check();
        onChange?.(e);
      }}
    />
  );
}
