import { anchorId } from "@/shared/lib/nav-target";
import type { ReactNode } from "react";
import { MoneyInput } from "@/shared/ui/money-input";
export function Panel({
  title,
  action,
  children,
  className = "",
  anchor,
  bare = false,
}: {
  title?: string;
  /** Inside a window with tabs: the tab already names the block, so no heading and no card frame. */
  bare?: boolean;
  /** The block an exact address can lead to (?focus=<anchor>, lib/nav-target.ts). */
  anchor?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`${bare ? "nv-bare" : "nav-panel"} ${className}`}
      id={anchor ? anchorId(anchor) : undefined}
    >
      {title && !bare && (
        <div className="nav-panel-heading">
          <h2>{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
export function Progress({ value, label }: { value: number; label: string }) {
  return (
    <div
      className="nav-progress"
      role="progressbar"
      aria-label={label}
      aria-valuenow={Math.round(value)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Field({
  label,
  name,
  type = "number",
  defaultValue,
  placeholder,
}: {
  label: string;
  name: string;
  type?: string;
  defaultValue?: string | number;
  placeholder?: string;
}) {
  return (
    <label className="nav-field">
      {label}
      {type === "number" ? (
        // amounts and counts: the app's own number field, «3 000 000» with spaces, the same in every browser
        <MoneyInput
          name={name}
          defaultValue={defaultValue}
          placeholder={placeholder}
          required
          min={1}
          step={1}
        />
      ) : (
        <input
          name={name}
          type={type}
          defaultValue={defaultValue}
          placeholder={placeholder}
          required
          maxLength={type === "text" ? 80 : undefined}
        />
      )}
    </label>
  );
}

/**
 * Tabs inside a window (categories, the operations history): a row of large buttons that scrolls sideways on a
 * narrow phone instead of wrapping. Only the open tab's content is rendered.
 */
export function ViewTabs<T extends string>({
  label,
  tabs,
  value,
  onChange,
  idPrefix,
}: {
  label: string;
  tabs: { id: T; label: string; badge?: number }[];
  value: T;
  onChange: (v: T) => void;
  idPrefix: string;
}) {
  return (
    <div className="nv-tabs" role="tablist" aria-label={label}>
      {tabs.map((x) => (
        <button
          key={x.id}
          type="button"
          role="tab"
          id={`${idPrefix}-tab-${x.id}`}
          aria-selected={x.id === value}
          aria-controls={`${idPrefix}-panel`}
          className={x.id === value ? "active" : undefined}
          onClick={() => onChange(x.id)}
        >
          {x.label}
          {!!x.badge && <span className="nv-tab-badge">{x.badge}</span>}
        </button>
      ))}
    </div>
  );
}
