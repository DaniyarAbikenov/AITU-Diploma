import { useEffect, useId, useRef, useState, type ComponentType, type ReactNode } from "react";

const LONG_PRESS_MS = 450;
const TOUCH_SHOW_MS = 3500;

type Icon = ComponentType<{ size?: number; "aria-hidden"?: boolean | "true" | "false" }>;

/**
 * A button with an icon and no visible words. The name is the aria-label, the longer description is a tooltip:
 * it opens on hover, on keyboard focus and on a long press on a touch screen, and closes on Escape, blur or leave.
 * A disabled button stays focusable (aria-disabled), so the tooltip can say why it is off. `label` is the accessible name, `tip` is the description shown (defaults to the label).
 */
export function IconAction({
  icon: Icon,
  label,
  tip,
  onClick,
  variant = "secondary",
  disabled,
  expanded,
  align = "start",
  type = "button",
}: {
  icon: Icon;
  label: string;
  tip?: ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "danger";
  disabled?: boolean;
  expanded?: boolean;
  align?: "start" | "end";
  type?: "button" | "submit";
}) {
  const id = useId();
  const [touchShown, setTouchShown] = useState(false);
  const press = useRef<number | undefined>(undefined);
  const hide = useRef<number | undefined>(undefined);
  const longPressed = useRef(false);
  const clear = () => {
    window.clearTimeout(press.current);
    press.current = undefined;
  };
  useEffect(
    () => () => {
      window.clearTimeout(press.current);
      window.clearTimeout(hide.current);
    },
    [],
  );
  const close = () => {
    clear();
    window.clearTimeout(hide.current);
    setTouchShown(false);
  };
  return (
    <span className={`nav-icon-wrap${touchShown ? " is-shown" : ""}`} data-align={align}>
      <button
        type={type}
        className={`nav-icon-btn nav-icon-${variant}`}
        aria-label={label}
        aria-describedby={id}
        aria-expanded={expanded}
        aria-disabled={disabled || undefined}
        onClick={(e) => {
          if (longPressed.current) {
            // the press was a request for the hint, not for the action
            longPressed.current = false;
            e.preventDefault();
            return;
          }
          if (!disabled) onClick?.();
        }}
        onPointerDown={(e) => {
          if (e.pointerType !== "touch" && e.pointerType !== "pen") return;
          longPressed.current = false;
          clear();
          press.current = window.setTimeout(() => {
            longPressed.current = true;
            setTouchShown(true);
            window.clearTimeout(hide.current);
            hide.current = window.setTimeout(() => setTouchShown(false), TOUCH_SHOW_MS);
          }, LONG_PRESS_MS);
        }}
        onPointerUp={clear}
        onPointerCancel={clear}
        onPointerLeave={clear}
        onContextMenu={(e) => {
          if (touchShown || longPressed.current) e.preventDefault(); // the long press must not open the system menu
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") close();
        }}
        onBlur={close}
      >
        <Icon size={18} aria-hidden="true" />
      </button>
      <span id={id} role="tooltip" className="nav-icon-tip">
        {tip ?? label}
      </span>
    </span>
  );
}
