import { tap } from "@/shared/lib/haptics";
import {
  Children,
  isValidElement,
  useEffect,
  useId,
  useRef,
  useState,
  type AriaAttributes,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import * as Popover from "@radix-ui/react-popover";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Check, ChevronDown } from "lucide-react";
import { ru } from "@/shared/i18n/ru";
import "./select.css";

const t = ru.select;

/** What `onChange` gets: shaped like the event of `<select>`, so `(e) => set(e.target.value)` works unchanged. */
export type SelectChange = {
  target: { value: string; name: string };
  currentTarget: { value: string; name: string };
};

type Option = { value: string; label: ReactNode; text: string; disabled: boolean };

type Props = AriaAttributes & {
  name?: string;
  value?: string | number | null;
  defaultValue?: string | number | null;
  onChange?: (e: SelectChange) => void;
  required?: boolean;
  disabled?: boolean;
  id?: string;
  className?: string;
  title?: string;
  /** `<option>` elements, as in `<select>`: `value` (or the text) is the value, `disabled` works as there. */
  children?: ReactNode;
};

const textOf = (node: ReactNode): string => {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement<{ children?: ReactNode }>(node)) return textOf(node.props.children);
  return "";
};

function optionsOf(children: ReactNode, out: Option[] = []): Option[] {
  Children.forEach(children, (child) => {
    if (!isValidElement<{ value?: unknown; disabled?: boolean; children?: ReactNode }>(child))
      return;
    if (child.type === "option") {
      const text = textOf(child.props.children);
      out.push({
        value: child.props.value === undefined ? text : String(child.props.value),
        label: child.props.children,
        text,
        disabled: !!child.props.disabled,
      });
    } else {
      optionsOf(child.props.children, out); // fragments and optgroups
    }
  });
  return out;
}

/** On a phone the list is a sheet at the bottom: a list under the field is cut off by the keyboard and the edge. */
const PHONE = "(pointer: coarse) and (max-width: 650px)";
function usePhone() {
  const [phone, setPhone] = useState(
    () => typeof window !== "undefined" && !!window.matchMedia?.(PHONE).matches,
  );
  useEffect(() => {
    const m = window.matchMedia?.(PHONE);
    if (!m?.addEventListener) return;
    const on = () => setPhone(m.matches);
    on();
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return phone;
}

const str = (v: string | number | null | undefined) =>
  v === null || v === undefined ? undefined : String(v);

/**
 * A drop-down list instead of `<select>`: the same look in every browser and on every phone, the list opens under
 * the field (above it when there is no room). Takes `<option>` children like `<select>`; with `name` the value goes
 * into the form as a hidden field, so `new FormData(form)` reads it as before. Keyboard: arrows, Home/End, Enter or
 * Space to pick, Escape to close, typing the first letters jumps to an option.
 */
export function Select({
  name,
  value,
  defaultValue,
  onChange,
  required,
  disabled,
  id,
  className,
  title,
  children,
  ...aria
}: Props) {
  const options = optionsOf(children);
  const firstEnabled = options.find((o) => !o.disabled)?.value ?? "";
  const [own, setOwn] = useState(() => str(defaultValue) ?? firstEnabled);
  const wanted = value !== undefined ? (str(value) ?? "") : own;
  // like a native select: a value that is not among the options shows (and submits) the first one
  const current =
    options.find((o) => o.value === wanted) ?? options.find((o) => o.value === firstEnabled);
  const selected = current?.value ?? "";

  const phone = usePhone();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const triggerId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const proxy = useRef<HTMLInputElement>(null);
  const typed = useRef({ text: "", at: 0 });

  const problem = required && !selected ? t.required : "";
  useEffect(() => proxy.current?.setCustomValidity(problem), [problem]);

  const pick = (o: Option) => {
    if (o.disabled) return;
    setOpen(false);
    trigger.current?.focus();
    if (o.value === selected) return;
    tap();
    if (value === undefined) setOwn(o.value);
    const target = { value: o.value, name: name ?? "" };
    onChange?.({ target, currentTarget: target });
  };

  const move = (from: number, step: 1 | -1) => {
    for (let i = from + step; i >= 0 && i < options.length; i += step) {
      if (!options[i].disabled) return i;
    }
    return from;
  };
  const openList = () => {
    if (disabled) return;
    setActive(
      Math.max(
        0,
        options.findIndex((o) => o.value === selected),
      ),
    );
    setOpen(true);
  };

  const typeahead = (key: string) => {
    const now = Date.now();
    const text = (now - typed.current.at < 700 ? typed.current.text : "") + key.toLowerCase();
    typed.current = { text, at: now };
    const start = open ? active : options.findIndex((o) => o.value === selected);
    const order = [...options.slice(start + 1), ...options.slice(0, start + 1)];
    const hit = order.find((o) => !o.disabled && o.text.trim().toLowerCase().startsWith(text));
    return hit ? options.indexOf(hit) : -1;
  };

  const onTriggerKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) {
      e.preventDefault();
      openList();
    } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const i = typeahead(e.key);
      if (i >= 0) pick(options[i]);
    }
  };

  const onListKey = (e: KeyboardEvent<HTMLUListElement>) => {
    const last = options.length - 1;
    let next = active;
    if (e.key === "ArrowDown") next = move(active, 1);
    else if (e.key === "ArrowUp") next = move(active, -1);
    else if (e.key === "Home") next = move(-1, 1);
    else if (e.key === "End") next = move(last + 1, -1);
    else if (e.key === "PageDown") next = Math.min(last, active + 8);
    else if (e.key === "PageUp") next = Math.max(0, active - 8);
    else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (options[active]) pick(options[active]);
      return;
    } else if (e.key === "Tab") {
      setOpen(false);
      return;
    } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      next = typeahead(e.key);
      if (next < 0) return;
    } else return;
    e.preventDefault();
    setActive(next);
  };

  // the active option stays in view while the arrows move it
  useEffect(() => {
    if (!open) return;
    // only the list scrolls, and only up and down: scrollIntoView would also move the dialog sideways
    const ul = list.current;
    const li = ul?.querySelector<HTMLElement>(`[data-index="${active}"]`);
    const box = ul && ul.scrollHeight > ul.clientHeight ? ul : ul?.parentElement;
    if (!li || !box) return;
    const row = li.getBoundingClientRect();
    const view = box.getBoundingClientRect();
    if (row.top < view.top) box.scrollTop -= view.top - row.top;
    else if (row.bottom > view.bottom) box.scrollTop += row.bottom - view.bottom;
  }, [open, active]);

  const listEl = (
    <ul
      ref={list}
      id={listId}
      role="listbox"
      tabIndex={-1}
      aria-labelledby={id ?? triggerId}
      aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
      onKeyDown={onListKey}
      // inside a <label> the click would go on to the field's button and open the list again
      onClick={(e) => e.preventDefault()}
    >
      {options.map((o, i) => (
        <li
          key={`${o.value}\u0000${i}`}
          id={`${listId}-${i}`}
          data-index={i}
          data-value={o.value}
          role="option"
          aria-selected={o.value === selected}
          aria-disabled={o.disabled || undefined}
          data-active={i === active || undefined}
          onPointerMove={() => !o.disabled && i !== active && setActive(i)}
          onClick={() => pick(o)}
        >
          <span>{o.label}</span>
          {o.value === selected && <Check size={16} aria-hidden />}
        </li>
      ))}
    </ul>
  );

  return (
    <span
      className={"ui-select" + (className ? " " + className : "")}
      data-open={open || undefined}
    >
      <Popover.Root open={open && !phone} onOpenChange={(v) => (v ? openList() : setOpen(false))}>
        <Popover.Trigger asChild>
          <button
            {...aria}
            ref={trigger}
            id={id ?? triggerId}
            type="button"
            className="ui-select-trigger"
            role="combobox"
            aria-haspopup="listbox"
            aria-expanded={open}
            aria-controls={open ? listId : undefined}
            aria-required={required || undefined}
            disabled={disabled}
            title={title}
            // the chosen value, readable as `button.value` like `select.value` (a plain button is never submitted)
            value={selected}
            onKeyDown={onTriggerKey}
            onClick={phone ? () => (open ? setOpen(false) : openList()) : undefined}
          >
            <span className="ui-select-value" data-placeholder={!current || undefined}>
              {current ? current.label : t.placeholder}
            </span>
            <ChevronDown className="ui-select-arrow" size={18} aria-hidden />
          </button>
        </Popover.Trigger>
        {/* not portaled: inside a dialog the list stays in its tree, so the dialog's scroll lock and focus trap
            let it scroll and be clicked */}
        <Popover.Content
          className="ui-select-panel"
          align="start"
          sideOffset={4}
          collisionPadding={8}
          onOpenAutoFocus={(e) => {
            e.preventDefault();
            list.current?.focus({ preventScroll: true });
          }}
          onCloseAutoFocus={(e) => {
            e.preventDefault();
            trigger.current?.focus();
          }}
        >
          {listEl}
        </Popover.Content>
      </Popover.Root>
      {phone && (
        <DialogPrimitive.Root open={open} onOpenChange={(v) => !v && setOpen(false)}>
          <DialogPrimitive.Portal>
            <DialogPrimitive.Overlay className="ui-select-backdrop" />
            <DialogPrimitive.Content
              className="ui-select-sheet"
              aria-describedby={undefined}
              onOpenAutoFocus={(e) => {
                e.preventDefault();
                list.current?.focus({ preventScroll: true });
              }}
              onCloseAutoFocus={(e) => {
                e.preventDefault();
                trigger.current?.focus({ preventScroll: true });
              }}
            >
              <DialogPrimitive.Title className="ui-select-sheet-title">
                {title ?? aria["aria-label"] ?? t.placeholder}
              </DialogPrimitive.Title>
              {listEl}
            </DialogPrimitive.Content>
          </DialogPrimitive.Portal>
        </DialogPrimitive.Root>
      )}
      {name !== undefined && (
        <input
          ref={proxy}
          className="ui-select-proxy"
          // a hidden field is enough for the form; a required list needs a real one for the browser's check
          type={required ? "text" : "hidden"}
          name={name}
          value={selected}
          required={required}
          disabled={disabled}
          tabIndex={-1}
          aria-hidden
          onChange={() => {}}
          onFocus={() => trigger.current?.focus()}
        />
      )}
    </span>
  );
}
