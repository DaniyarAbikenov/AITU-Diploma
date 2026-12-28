import { useEffect, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { IconAction } from "@/shared/ui/IconAction";

const t = ru.refresh;
const dayKey = () => new Date().toDateString();

/**
 * «Обновить данные»: the limit, the forecast and the cards are not recalculated at every opening, only after a change,
 * on the first visit of a new day and here. The button makes the server forget what it kept for the person and the
 * screens ask again. The same refresh runs by itself when the tab comes back and the day has changed.
 */
export function useRefresh() {
  const qc = useQueryClient();
  const run = useMutation({
    mutationFn: () => api.refresh(),
    onSettled: () => qc.invalidateQueries(),
  });
  const day = useRef(dayKey());
  const mutate = run.mutate;
  useEffect(() => {
    const onShow = () => {
      if (document.visibilityState !== "visible" || day.current === dayKey()) return;
      day.current = dayKey();
      mutate();
    };
    document.addEventListener("visibilitychange", onShow);
    window.addEventListener("focus", onShow);
    return () => {
      document.removeEventListener("visibilitychange", onShow);
      window.removeEventListener("focus", onShow);
    };
  }, [mutate]);
  return run;
}

export function RefreshButton() {
  const run = useRefresh();
  return (
    <span className={run.isPending ? "nav-refresh nav-refreshing" : "nav-refresh"}>
      <IconAction
        icon={RefreshCw}
        label={t.label}
        tip={run.isPending ? t.running : t.tip}
        disabled={run.isPending}
        onClick={() => run.mutate()}
        align="end"
      />
    </span>
  );
}
