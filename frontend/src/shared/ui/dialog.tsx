"use client";

import * as React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";

import { cn } from "@/shared/lib/utils";
import { webApp } from "@/shared/lib/telegram";
import "./dialog.css";

const Dialog = DialogPrimitive.Root;

const DialogTrigger = DialogPrimitive.Trigger;

const DialogPortal = DialogPrimitive.Portal;

const DialogClose = DialogPrimitive.Close;

const DialogOverlay = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Overlay>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Overlay>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Overlay
    ref={ref}
    className={cn(
      "fixed inset-0 z-50 bg-black/80  data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0",
      className,
    )}
    {...props}
  />
));
DialogOverlay.displayName = DialogPrimitive.Overlay.displayName;

/** The on-screen keyboard and the browser bars cover the layout viewport; the dialog is sized by what is visible:
 * `--vvh` is the visible height, `--kb` what is covered at the bottom. */
function useVisibleViewport() {
  const [style, setStyle] = React.useState<React.CSSProperties>({});
  React.useEffect(() => {
    const vv = window.visualViewport;
    const tg = webApp();
    if (!vv) return;
    const update = () => {
      // a pinch zoom also shrinks the visual viewport: leave the CSS fallback then
      if (vv.scale > 1.01) return setStyle({});
      // Telegram on iOS does not always shrink the visual viewport when the keyboard opens, but it always reports the
      // height of what is visible to the Mini App: the smaller of the two is what the person can see
      const own = tg?.viewportHeight;
      const height = own && own > 0 ? Math.min(vv.height, own) : vv.height;
      setStyle({
        "--vvh": `${Math.round(height)}px`,
        "--kb": `${Math.max(0, Math.round(window.innerHeight - height - vv.offsetTop))}px`,
      } as React.CSSProperties);
    };
    update();
    vv.addEventListener("resize", update);
    vv.addEventListener("scroll", update);
    tg?.onEvent?.("viewportChanged", update);
    return () => {
      vv.removeEventListener("resize", update);
      vv.removeEventListener("scroll", update);
      tg?.offEvent?.("viewportChanged", update);
    };
  }, []);
  return style;
}

const DialogBody = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content>
>(({ style, onFocus, ...props }, ref) => {
  const visible = useVisibleViewport();
  // the keyboard takes a big part of the screen: the dialog gets compact (see dialog.css) and keeps the field in view
  const typing = parseInt(String((visible as Record<string, unknown>)["--kb"] ?? 0), 10) > 120;
  return (
    <DialogPrimitive.Content
      ref={ref}
      data-dialog=""
      data-typing={typing || undefined}
      style={{ ...visible, ...style }}
      onFocus={(e) => {
        onFocus?.(e);
        const el = e.target;
        if (el.matches?.("input:not([type=checkbox]):not([type=radio]), textarea")) {
          // after the keyboard has opened and the dialog has been resized
          setTimeout(
            () => el.scrollIntoView?.({ block: "center", inline: "nearest", behavior: "smooth" }),
            250,
          );
        }
      }}
      {...props}
    />
  );
});
DialogBody.displayName = "DialogBody";

const DialogContent = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content>
>(({ className, children, ...props }, ref) => (
  <DialogPortal>
    <DialogOverlay />
    <DialogBody
      ref={ref}
      className={cn(
        "fixed left-[50%] top-[50%] z-50 grid w-full max-w-lg translate-x-[-50%] translate-y-[-50%] gap-4 border bg-background p-6 shadow-lg duration-200 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 sm:rounded-lg",
        className,
      )}
      {...props}
    >
      {children}
      <DialogPrimitive.Close
        data-dialog-close=""
        className="absolute right-4 top-4 rounded-sm opacity-70 ring-offset-background cursor-pointer transition-opacity hover:opacity-100 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:pointer-events-none data-[state=open]:bg-accent data-[state=open]:text-muted-foreground"
      >
        <X className="h-4 w-4" />
        <span className="sr-only">Close</span>
      </DialogPrimitive.Close>
    </DialogBody>
  </DialogPortal>
));
DialogContent.displayName = DialogPrimitive.Content.displayName;

const DialogHeader = ({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) => (
  <div
    data-dialog-header=""
    className={cn("flex flex-col space-y-1.5 text-center sm:text-left", className)}
    {...props}
  />
);
DialogHeader.displayName = "DialogHeader";

const DialogFooter = ({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) => (
  <div
    className={cn("flex flex-col-reverse sm:flex-row sm:justify-end sm:space-x-2", className)}
    {...props}
  />
);
DialogFooter.displayName = "DialogFooter";

/** The buttons of a dialog: they stay at the bottom while the content scrolls. Errors of the form go inside too. */
const DialogActions = ({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) => (
  <div className={cn("nav-actions nav-foot", className)} {...props} />
);

const DialogTitle = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Title>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Title>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Title
    ref={ref}
    className={cn("text-lg font-semibold leading-none tracking-tight", className)}
    {...props}
  />
));
DialogTitle.displayName = DialogPrimitive.Title.displayName;

const DialogDescription = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Description>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Description>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Description
    ref={ref}
    className={cn("text-sm text-muted-foreground", className)}
    {...props}
  />
));
DialogDescription.displayName = DialogPrimitive.Description.displayName;

export {
  Dialog,
  DialogPortal,
  DialogOverlay,
  DialogTrigger,
  DialogClose,
  DialogContent,
  DialogHeader,
  DialogFooter,
  DialogActions,
  DialogTitle,
  DialogDescription,
};
