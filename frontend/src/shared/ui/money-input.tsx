import { useEffect, useLayoutEffect, useRef, useState, type InputHTMLAttributes } from "react";
import { ru } from "@/shared/i18n/ru";
import { caretIn, cleanAmount, formatAmount, toRaw } from "@/shared/lib/money-input";

type Props = Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "type" | "value" | "defaultValue" | "onChange" | "min" | "max" | "step"
> & {
  /** The form field name: it carries the plain number ("3000000"), not the shown text. */
  name?: string;
  value?: string | number | null;
  defaultValue?: string | number | null;
  /** Gets the plain number string ("" when empty). */
  onValueChange?: (raw: string) => void;
  min?: number;
  max?: number;
  /** below 0.1 (or "any") allows two decimals, otherwise one */
  step?: number | "any";
};

/**
 * An amount field: 3000000 is shown as "3 000 000", the value stays a number in a hidden field with the same name
 * (so `new FormData(form)` and `Number(...)` work as with `<input type="number">`), the caret stays put while typing.
 */
export function MoneyInput({
  name,
  value,
  defaultValue,
  onValueChange,
  min,
  max,
  step = 1,
  required,
  ...rest
}: Props) {
  // tenge go to one decimal; foreign money and "any" keep cents
  const decimals = step === "any" || step < 0.1 ? 2 : 1;
  const rules = { decimals, negative: min === undefined || min < 0 };
  const [own, setOwn] = useState(() => toRaw(defaultValue));
  const raw = value !== undefined ? toRaw(value) : own;
  const ref = useRef<HTMLInputElement>(null);
  const caret = useRef<number | null>(null);
  const shown = formatAmount(raw);
  const n = raw === "" ? null : Number(raw);
  const problem =
    raw !== "" && (n === null || !Number.isFinite(n))
      ? ru.common.notANumber
      : n !== null && min !== undefined && n < min
        ? ru.common.minValue(formatAmount(String(min)))
        : n !== null && max !== undefined && n > max
          ? ru.common.maxValue(formatAmount(String(max)))
          : "";
  useEffect(() => ref.current?.setCustomValidity(problem), [problem]);
  useLayoutEffect(() => {
    const el = ref.current;
    if (caret.current !== null && el && document.activeElement === el) {
      el.setSelectionRange(caret.current, caret.current);
    }
    caret.current = null;
  });
  return (
    <>
      <input
        {...rest}
        ref={ref}
        type="text"
        inputMode={decimals ? "decimal" : "numeric"}
        autoComplete="off"
        required={required}
        value={shown}
        onChange={(e) => {
          const text = e.target.value;
          const next = cleanAmount(text, rules);
          const before = cleanAmount(
            text.slice(0, e.target.selectionStart ?? text.length),
            rules,
          ).length;
          caret.current = caretIn(formatAmount(next), before);
          if (value === undefined) setOwn(next);
          onValueChange?.(next);
        }}
      />
      {name && <input type="hidden" name={name} value={raw === "-" ? "" : raw} />}
    </>
  );
}
