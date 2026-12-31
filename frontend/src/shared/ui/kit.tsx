import { Info } from "lucide-react";
import { cn } from "@/shared/lib/utils";
import { formatDate } from "@/shared/lib/format";
import { ru } from "@/shared/i18n/ru";

/** Every estimate shows its date (product honesty requirement). The model version is not shown to users. */
export function EstimateNote({ asOf }: { asOf: string }) {
  return (
    <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
      <Info className="size-3.5" aria-hidden /> {ru.rest.misc.estimateOn(formatDate(asOf, true))}
    </p>
  );
}

export function Loading({
  rows = 3,
  h = 56,
  className,
}: {
  rows?: number;
  h?: number;
  className?: string;
}) {
  return (
    <div
      className={cn("nv-skel-stack", className)}
      aria-busy="true"
      role="status"
      aria-label={ru.common.loading}
    >
      {Array.from({ length: rows }, (_, i) => (
        <span key={i} className="nv-skel" aria-hidden style={{ height: h }} />
      ))}
    </div>
  );
}

/**
 * One loading picture for the whole screen: the shape of the hero and a few blocks under it. The route and the
 * signed-in shell both show it, so waiting for the session and then for the numbers is one skeleton, not two.
 */
export function PageSkeleton() {
  return (
    <div className="nv-skel-stack" aria-busy="true" role="status" aria-label={ru.common.loading}>
      <span className="nv-skel" aria-hidden style={{ height: 48, width: "60%" }} />
      <span className="nv-skel" aria-hidden style={{ height: 20, width: "40%" }} />
      <span className="nv-skel" aria-hidden style={{ height: 44 }} />
      <span className="nv-skel" aria-hidden style={{ height: 72 }} />
      <span className="nv-skel" aria-hidden style={{ height: 72 }} />
    </div>
  );
}
