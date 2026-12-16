import { useState, type ReactNode } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

/** A figure that opens what it is made of. It works by a tap or a click, never by hovering: on a phone there is no
 * pointer to hover with. The window is a sheet at the bottom of a phone (components/ui/dialog.css). */
export function FactChip({
  children,
  title,
  description,
  sheet,
  className = "nv-chip",
}: {
  children: ReactNode;
  title: string;
  description?: ReactNode;
  /** The content of the window; `close` lets a button inside lead away. */
  sheet: (close: () => void) => ReactNode;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className={className}
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        {children}
      </button>
      <FactSheet open={open} onOpenChange={setOpen} title={title} description={description}>
        {sheet(() => setOpen(false))}
      </FactSheet>
    </>
  );
}

export function FactSheet({
  open,
  onOpenChange,
  title,
  description,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="navigator nav-dialog nv-sheet"
        {...(description ? {} : { "aria-describedby": undefined })}
      >
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}

/** Rows of a window: what on the left, how much on the right. */
export function FactRows({ rows }: { rows: [label: ReactNode, value: ReactNode][] }) {
  return (
    <div className="nav-formula">
      {rows.map(([label, value], i) => (
        <div key={i}>
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}
