import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { WifiOff } from "lucide-react";
import { ru } from "@/shared/i18n/ru";
import { useConnectionLost } from "@/shared/lib/connection";
import "@/shared/styles/navigator.css";

const RETRY_MS = 10_000;

/** A quiet notice while the server is out of reach; asks again until it answers, then refreshes everything. */
export function ConnectionBanner() {
  const lost = useConnectionLost(),
    client = useQueryClient(),
    was = useRef(false);
  useEffect(() => {
    if (!lost) {
      if (was.current) void client.invalidateQueries();
      was.current = false;
      return;
    }
    was.current = true;
    const retry = () => void client.refetchQueries({ type: "active" }, { cancelRefetch: false });
    const timer = setInterval(retry, RETRY_MS);
    window.addEventListener("online", retry);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", retry);
    };
  }, [lost, client]);
  if (!lost) return null;
  return (
    <div className="nav-offline" role="status">
      <WifiOff size={16} />
      {ru.common.offline}
    </div>
  );
}
