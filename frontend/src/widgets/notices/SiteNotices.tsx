import { useEffect, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import { API_MODE, q } from "@/shared/api/client";
import { PublicFrame } from "@/widgets/shell/PublicFrame";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import "./site-notices.css";

const t = ru.site;
/** The way in for an administrator stays open under maintenance. */
const OPEN = ["/login", "/admin", "/privacy", "/consent"];

/** The administrator's announcement over every page, and the maintenance page instead of the site. */
export function SiteNotices({ children }: { children: ReactNode }) {
  const session = useSession();
  const client = useQueryClient();
  const path = useRouterState({ select: (s) => s.location.pathname });
  const site = useQuery({
    ...q.siteState,
    enabled: API_MODE === "real" && typeof window !== "undefined",
  }).data;
  const closed = site?.maintenance ?? null;
  useEffect(() => {
    // the site is open again: what was refused meanwhile is asked anew
    if (!closed) return undefined;
    return () => void client.invalidateQueries();
  }, [closed, client]);
  if (closed && session?.user.role !== "admin" && !session?.back && !OPEN.includes(path))
    return (
      <PublicFrame>
        <div className="nav-panel nav-public-card" role="status">
          <h1>{t.maintenance}</h1>
          <p>{closed}</p>
        </div>
      </PublicFrame>
    );
  return (
    <>
      {closed && session?.user.role === "admin" && (
        <div className="navigator site-notice" role="status">
          {t.maintenanceOn}
        </div>
      )}
      {site?.announcement && (
        <div className="navigator site-notice" role="status">
          {site.announcement}
        </div>
      )}
      {children}
    </>
  );
}
