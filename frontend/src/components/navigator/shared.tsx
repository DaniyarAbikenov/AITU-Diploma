import { anchorId } from "@/lib/nav-target";
import type { ReactNode } from "react";
export function Panel({
  title,
  action,
  children,
  className = "",
  anchor,
}: {
  title?: string;
  /** The block an exact address can lead to (?focus=<anchor>, lib/nav-target.ts). */
  anchor?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`nav-panel ${className}`} id={anchor ? anchorId(anchor) : undefined}>
      {title && (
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
      <input
        name={name}
        type={type}
        defaultValue={defaultValue}
        placeholder={placeholder}
        required
        min={type === "number" ? 1 : undefined}
        step={type === "number" ? 1 : undefined}
        maxLength={type === "text" ? 80 : undefined}
      />
    </label>
  );
}
