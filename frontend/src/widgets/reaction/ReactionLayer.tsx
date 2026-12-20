import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogActions,
} from "@/shared/ui/dialog";
import type { Reaction } from "@/shared/lib/navigator-reactions";
import { Companion } from "@/entities/path/Companion";

const SHOWN_MS = 7000;

/** The companion's answer to a significant event. With animations off it stands still. */
export function ReactionLayer({
  reaction,
  animate,
  onClose,
}: {
  reaction: Reaction | null;
  animate: boolean;
  onClose: () => void;
}) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    if (!reaction || reaction.kind === "reached") return;
    const timer = setTimeout(() => close.current(), SHOWN_MS);
    return () => clearTimeout(timer);
  }, [reaction]);
  const motion = animate ? "animate" : "still";
  return (
    <>
      {/* The live region stays mounted so that the new text is announced. */}
      <div role="status">
        {reaction && reaction.kind !== "reached" && (
          <div className={`nv-reaction ${motion} ${reaction.kind}`}>
            <Companion size={reaction.kind === "level" ? 72 : 56} mood="happy" />
            <div>
              <strong>{reaction.title}</strong>
              <p>{reaction.text}</p>
            </div>
            <button aria-label="Закрыть" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
        )}
      </div>
      <Dialog open={reaction?.kind === "reached"} onOpenChange={(v) => !v && onClose()}>
        <DialogContent className={`navigator nav-dialog nv-reached ${motion}`}>
          <Companion size={136} mood="happy" />
          <DialogHeader>
            <DialogTitle>{reaction?.title}</DialogTitle>
            <DialogDescription>{reaction?.text}</DialogDescription>
          </DialogHeader>
          <DialogActions>
            <button className="nav-primary" onClick={onClose}>
              Продолжить
            </button>
          </DialogActions>
        </DialogContent>
      </Dialog>
    </>
  );
}
