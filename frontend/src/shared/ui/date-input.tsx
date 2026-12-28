import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type InputHTMLAttributes,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { createPortal } from "react-dom";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { ru } from "@/shared/i18n/ru";
import { formatDate, formatMonth } from "@/shared/lib/format";
import { todayIn } from "@/shared/lib/safe-to-spend";
import {
  caretAfterDigits,
  dayPresets,
  isoDay,
  isoMonth,
  maskDigits,
  monthPresets,
  monthWeeks,
  parseDay,
  parseMonth,
  shiftDay,
  shiftMonthIso,
  showDay,
  showMonth,
  within,
  type PresetKind,
} from "@/shared/lib/date-input";
import "./date-input.css";

type Props = Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "type" | "value" | "defaultValue" | "onChange" | "min" | "max" | "step"
> & {
  /** The form field name: it carries ISO ("2026-03-12" or "2026-03"), not the shown text. */
  name?: string;
  value?: string | null;
  defaultValue?: string | null;
  /** Gets ISO, or "" while the field is empty or the text is not a date yet. */
  onValueChange?: (iso: string) => void;
  /** ISO bounds, like the native input's min and max */
  min?: string;
  max?: string;
};

type DayProps = Props & {
  /** Quick picks under the calendar; by default past ones when the field cannot go past today, future ones otherwise. */
  presets?: PresetKind;
};

const t = ru.dateInput;

/**
 * A date field instead of `<input type="date">`: the date is typed as «12.03.2026» (the dots come by themselves,
 * so a phone's number pad is enough) or picked in a calendar that opens under the field, with a month and year
 * switch and quick picks. The value stays ISO in a hidden field with the same name, so `new FormData(form)` reads
 * it as before.
 */
export function DateInput({ presets, ...props }: DayProps) {
  return <Picker kind="day" presets={presets} {...props} />;
}

/** The same for `<input type="month">`: «03.2026» typed or picked, ISO "2026-03" in the form. */
export function MonthInput(props: Props) {
  return <Picker kind="month" {...props} />;
}

type View = "days" | "months" | "years";

function Picker({
  kind,
  presets,
  name,
  value,
  defaultValue,
  onValueChange,
  min,
  max,
  required,
  disabled,
  id,
  className,
  onBlur,
  ...rest
}: Props & { kind: "day" | "month"; presets?: PresetKind }) {
  const day = kind === "day";
  const parse = day ? parseDay : parseMonth;
  const show = day ? showDay : showMonth;
  const groups = day ? [2, 2, 4] : [2, 4];

  const [text, setText] = useState(() => show(value ?? defaultValue));
  const parsed = parse(text);
  // a controlled value changed from outside: show it, unless the text already means it
  const [seen, setSeen] = useState(value);
  if (value !== undefined && value !== seen) {
    setSeen(value);
    if ((value ?? "") !== (parsed ?? "")) setText(show(value));
  }

  const input = useRef<HTMLInputElement>(null);
  const caret = useRef<number | null>(null);
  const wrap = useRef<HTMLSpanElement>(null);
  const panelId = useId();
  const [open, setOpen] = useState(false);

  const problem =
    text.trim() && !parsed
      ? day
        ? t.badDay
        : t.badMonth
      : parsed && min && parsed < min
        ? t.notBefore(show(min))
        : parsed && max && parsed > max
          ? t.notAfter(show(max))
          : "";
  const floating = useRef<HTMLDivElement>(null);
  useEffect(() => input.current?.setCustomValidity(problem), [problem]);
  useLayoutEffect(() => {
    const el = input.current;
    if (caret.current !== null && el && document.activeElement === el) {
      el.setSelectionRange(caret.current, caret.current);
    }
    caret.current = null;
  });

  const commit = (next: string) => {
    const before = parsed ?? "";
    setText(next);
    const after = parse(next) ?? "";
    if (after !== before) onValueChange?.(after);
  };
  const pick = (iso: string) => {
    commit(show(iso));
    setOpen(false);
    input.current?.focus();
  };

  // Escape closes the calendar only: a window listener in the capture phase runs before the dialog's own
  useEffect(() => {
    if (!open) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      setOpen(false);
      input.current?.focus();
    };
    const onDown = (e: PointerEvent) => {
      const at = e.target as Node;
      if (wrap.current && !wrap.current.contains(at) && !floating.current?.contains(at))
        setOpen(false);
    };
    window.addEventListener("keydown", onKey, true);
    document.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      document.removeEventListener("pointerdown", onDown);
    };
  }, [open]);

  return (
    <span
      className={"date-input" + (className ? " " + className : "")}
      ref={wrap}
      data-open={open || undefined}
    >
      <span className="date-input-box">
        <input
          {...rest}
          ref={input}
          id={id}
          className="date-input-text"
          type="text"
          inputMode="numeric"
          autoComplete="off"
          placeholder={rest.placeholder ?? (day ? t.dayPlaceholder : t.monthPlaceholder)}
          maxLength={day ? 10 : 7}
          required={required}
          disabled={disabled}
          value={text}
          onChange={(e) => {
            const raw = e.target.value;
            const next = maskDigits(raw, groups);
            const digitsBefore = raw
              .slice(0, e.target.selectionStart ?? raw.length)
              .replace(/\D/g, "").length;
            caret.current = next === raw ? null : caretAfterDigits(next, digitsBefore);
            commit(next);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" && e.altKey) {
              e.preventDefault();
              setOpen(true);
            }
            rest.onKeyDown?.(e);
          }}
          onBlur={(e) => {
            // «1.3.26» becomes «01.03.2026» once the person leaves the field: a short year is read only here
            const full = parse(text, true);
            if (full && text !== show(full)) commit(show(full));
            onBlur?.(e);
          }}
        />
        <button
          type="button"
          className="date-input-toggle"
          aria-label={t.open}
          title={t.open}
          aria-expanded={open}
          aria-controls={open ? panelId : undefined}
          disabled={disabled}
          onClick={() => setOpen((o) => !o)}
        >
          <CalendarDays size={18} aria-hidden />
        </button>
      </span>
      {open && (
        <Floating anchor={wrap} panel={floating}>
          <Calendar
            id={panelId}
            kind={kind}
            value={parsed}
            min={min}
            max={max}
            presets={presets ?? (max && max <= todayIn() ? "past" : "future")}
            canClear={!required && !!text}
            onPick={pick}
            onClear={() => {
              commit("");
              setOpen(false);
              input.current?.focus();
            }}
          />
        </Floating>
      )}
      {name && <input type="hidden" name={name} value={parsed ?? ""} />}
    </span>
  );
}

/**
 * The calendar floats above the page: in a portal on the body, placed from the field's rectangle, flipped above
 * when the space below is short, re-placed on scroll and resize. It never takes room in the layout.
 * Inside a window or sheet it stays in the flow instead: there a portal would sit outside the window's focus
 * trap, and the window scrolls with it.
 */
function Floating({
  anchor,
  panel,
  children,
}: {
  anchor: RefObject<HTMLElement | null>;
  panel: RefObject<HTMLDivElement | null>;
  children: ReactNode;
}) {
  const inWindow = !!anchor.current?.closest('[role="dialog"], .nav-dialog, .nav-sheet');
  const [at, setAt] = useState<{ left: number; top: number } | null>(null);
  useLayoutEffect(() => {
    if (inWindow) return;
    const place = () => {
      const box = anchor.current?.querySelector(".date-input-box") ?? anchor.current;
      const el = panel.current;
      if (!box || !el) return;
      const r = box.getBoundingClientRect();
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      const gap = 6;
      const below = window.innerHeight - r.bottom - gap;
      const top = below >= h || r.top < h + gap ? r.bottom + gap : r.top - h - gap;
      const left = Math.max(8, Math.min(r.left, window.innerWidth - w - 8));
      setAt((p) => (p && p.left === left && p.top === top ? p : { left, top }));
    };
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  });
  if (inWindow) return <>{children}</>;
  return createPortal(
    <div
      ref={panel}
      className="navigator date-input-float"
      style={{ top: at?.top ?? 0, left: at?.left ?? 0, visibility: at ? "visible" : "hidden" }}
    >
      {children}
    </div>,
    document.body,
  );
}

function Calendar({
  id,
  kind,
  value,
  min,
  max,
  presets,
  canClear,
  onPick,
  onClear,
}: {
  id: string;
  kind: "day" | "month";
  value: string | null;
  min?: string;
  max?: string;
  presets: PresetKind;
  canClear: boolean;
  onPick: (iso: string) => void;
  onClear: () => void;
}) {
  const today = todayIn();
  const day = kind === "day";
  // where the calendar opens: the chosen date, else today moved inside the bounds
  const start = value ?? (min && today < min ? min : max && today > max ? max : today);
  const [view, setView] = useState<View>(day ? "days" : "months");
  const [month, setMonth] = useState(start.slice(0, 7));
  const [focusDay, setFocusDay] = useState(day ? start.slice(0, 10) : "");
  const grid = useRef<HTMLDivElement>(null);
  const moved = useRef(true); // focus the cursor when the calendar opens and after an arrow key
  const year = +month.slice(0, 4);

  useEffect(() => {
    if (!moved.current) return;
    moved.current = false;
    grid.current?.querySelector<HTMLButtonElement>("[tabindex='0']")?.focus();
  });

  const minMonth = min?.slice(0, 7);
  const maxMonth = max?.slice(0, 7);
  const monthOff = (ym: string) => !within(ym, minMonth, maxMonth);
  const yearOff = (y: number) => (!!min && y < +min.slice(0, 4)) || (!!max && y > +max.slice(0, 4));

  const moveDay = (e: KeyboardEvent, iso: string) => {
    const step: Record<string, () => string> = {
      ArrowLeft: () => shiftDay(iso, -1),
      ArrowRight: () => shiftDay(iso, 1),
      ArrowUp: () => shiftDay(iso, -7),
      ArrowDown: () => shiftDay(iso, 7),
      PageUp: () => shiftDay(iso, 0, -1),
      PageDown: () => shiftDay(iso, 0, 1),
      Home: () => iso.slice(0, 8) + "01",
    };
    const go = step[e.key];
    if (!go) return;
    e.preventDefault();
    const next = go();
    setFocusDay(next);
    setMonth(next.slice(0, 7));
    moved.current = true;
  };

  const header = (
    title: string,
    label: string,
    onTitle: (() => void) | null,
    prev: () => void,
    next: () => void,
    names: [string, string],
    prevOff: boolean,
    nextOff: boolean,
  ) => (
    <div className="date-input-head">
      <button
        type="button"
        className="date-input-arrow"
        aria-label={names[0]}
        disabled={prevOff}
        onClick={prev}
      >
        <ChevronLeft size={18} aria-hidden />
      </button>
      {onTitle ? (
        <button
          type="button"
          className="date-input-title"
          aria-label={`${title}. ${label}`}
          onClick={onTitle}
        >
          {title}
        </button>
      ) : (
        <span className="date-input-title" aria-live="polite">
          {title}
        </span>
      )}
      <button
        type="button"
        className="date-input-arrow"
        aria-label={names[1]}
        disabled={nextOff}
        onClick={next}
      >
        <ChevronRight size={18} aria-hidden />
      </button>
    </div>
  );

  const quick = day ? dayPresets(today, presets, min, max) : monthPresets(today, min, max);

  return (
    <div id={id} className="date-input-panel" role="group" aria-label={t.calendar}>
      {view === "days" && (
        <>
          {header(
            formatMonth(month),
            t.pickMonth,
            () => setView("months"),
            () => setMonth(shiftMonthIso(month, -1)),
            () => setMonth(shiftMonthIso(month, 1)),
            [t.prevMonth, t.nextMonth],
            !!minMonth && month <= minMonth,
            !!maxMonth && month >= maxMonth,
          )}
          <div className="date-input-days" ref={grid} role="grid" aria-label={formatMonth(month)}>
            <div className="date-input-row" role="row">
              {t.weekdays.map((w) => (
                <span key={w} className="date-input-weekday" role="columnheader" aria-label={w}>
                  {w}
                </span>
              ))}
            </div>
            {monthWeeks(month).map((week, i) => (
              <div className="date-input-row" role="row" key={i}>
                {week.map((d, j) => {
                  if (d === null)
                    return <span key={j} role="gridcell" className="date-input-blank" />;
                  const iso = isoDay(year, +month.slice(5, 7), d);
                  // the cursor stays in the shown month: when it is elsewhere, the 1st (or the chosen day) takes it
                  const cursor =
                    focusDay.slice(0, 7) === month
                      ? focusDay
                      : value?.slice(0, 7) === month
                        ? value
                        : `${month}-01`;
                  return (
                    <span role="gridcell" key={j}>
                      <button
                        type="button"
                        className="date-input-day"
                        data-today={iso === today || undefined}
                        aria-pressed={iso === value}
                        aria-label={formatDate(iso, true)}
                        aria-current={iso === today ? "date" : undefined}
                        tabIndex={iso === cursor ? 0 : -1}
                        disabled={!within(iso, min, max)}
                        onFocus={() => setFocusDay(iso)}
                        onKeyDown={(e) => moveDay(e, iso)}
                        onClick={() => onPick(iso)}
                      >
                        {d}
                      </button>
                    </span>
                  );
                })}
              </div>
            ))}
          </div>
        </>
      )}
      {view === "months" && (
        <>
          {header(
            String(year),
            t.pickYear,
            () => setView("years"),
            () => setMonth(isoMonth(year - 1, +month.slice(5, 7))),
            () => setMonth(isoMonth(year + 1, +month.slice(5, 7))),
            [t.prevYear, t.nextYear],
            yearOff(year - 1),
            yearOff(year + 1),
          )}
          <div className="date-input-grid" ref={grid}>
            {t.monthsShort.map((label, i) => {
              const ym = isoMonth(year, i + 1);
              const chosen = value?.slice(0, 7) === ym;
              return (
                <button
                  type="button"
                  key={ym}
                  className="date-input-cell"
                  aria-pressed={chosen}
                  aria-label={formatMonth(ym)}
                  data-today={ym === today.slice(0, 7) || undefined}
                  tabIndex={ym === month ? 0 : -1}
                  disabled={monthOff(ym)}
                  onClick={() => {
                    if (!day) return onPick(ym);
                    setMonth(ym);
                    setView("days");
                    moved.current = true;
                  }}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </>
      )}
      {view === "years" && (
        <YearGrid
          year={year}
          chosen={value ? +value.slice(0, 4) : null}
          off={yearOff}
          header={header}
          gridRef={grid}
          onPick={(y) => {
            setMonth(isoMonth(y, +month.slice(5, 7)));
            setView("months");
            moved.current = true;
          }}
        />
      )}
      {(quick.length > 0 || canClear) && (
        <div className="date-input-quick">
          {quick.map((p) => (
            <button
              type="button"
              key={p.key}
              className="date-input-chip"
              onClick={() => onPick(p.value)}
            >
              {t.presets[p.key]}
            </button>
          ))}
          {canClear && (
            <button type="button" className="date-input-chip date-input-clear" onClick={onClear}>
              {t.clear}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function YearGrid({
  year,
  chosen,
  off,
  header,
  gridRef,
  onPick,
}: {
  year: number;
  chosen: number | null;
  off: (y: number) => boolean;
  header: (
    title: string,
    label: string,
    onTitle: null,
    prev: () => void,
    next: () => void,
    names: [string, string],
    prevOff: boolean,
    nextOff: boolean,
  ) => ReactNode;
  gridRef: RefObject<HTMLDivElement | null>;
  onPick: (y: number) => void;
}) {
  const [first, setFirst] = useState(year - 7);
  const years = Array.from({ length: 12 }, (_, i) => first + i);
  return (
    <>
      {header(
        `${first} – ${first + 11}`,
        "",
        null,
        () => setFirst(first - 12),
        () => setFirst(first + 12),
        [t.prevYears, t.nextYears],
        off(first - 1),
        off(first + 12),
      )}
      <div className="date-input-grid" ref={gridRef}>
        {years.map((y) => (
          <button
            type="button"
            key={y}
            className="date-input-cell"
            aria-pressed={y === chosen}
            tabIndex={y === year ? 0 : -1}
            disabled={off(y)}
            onClick={() => onPick(y)}
          >
            {y}
          </button>
        ))}
      </div>
    </>
  );
}
