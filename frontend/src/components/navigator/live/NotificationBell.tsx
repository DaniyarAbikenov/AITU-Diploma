import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { api, q } from "@/api/client";
import type { AppNotification, Notifications } from "@/api/types";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ru } from "@/i18n/ru";
import { badgeText, dayWords, notificationWords } from "@/lib/notifications";
import type { Tab } from "../model";
import { parseTarget } from "../url-state";
import { cardTab } from "../card-tab";

const t = ru.notifications;
/** Insights and the review queue are about now: no date under them. */
const DATED = new Set<AppNotification["kind"]>([
  "payment_due",
  "payment_late",
  "planned_due",
  "import",
  "gap_ahead",
]);

/**
 * The notification centre in the corner: a bell with the number of unread notifications; a click opens the list
 * (services/notifications.py gathers it from payments, smart cards, the review queue and imports). Opening an item
 * marks it read and goes to its screen; «Прочитать все» marks the rest.
 */
export function NotificationBell({
  go,
}: {
  go: (t: Tab, extra?: Record<string, string | null>) => void;
}) {
  const qc = useQueryClient();
  const list = useQuery(q.notifications);
  const [open, setOpen] = useState(false);
  const unread = list.data?.unread ?? 0;
  const items = list.data?.items ?? [];
  const read = async (ids?: string[]) => {
    try {
      qc.setQueryData<Notifications>(["notifications"], await api.readNotifications(ids));
    } catch {
      /* not read this time: it stays unread and the next list tells */
    }
  };
  const openItem = (n: AppNotification) => {
    setOpen(false);
    if (!n.read) void read([n.id]);
    const { tab, extra } = parseTarget(n.target);
    go(cardTab(tab), extra);
  };
  const badge = badgeText(unread);
  return (
    <>
      <button
        type="button"
        className="nav-bell"
        aria-label={unread ? t.bellUnread(unread) : t.bell}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(true)}
      >
        <Bell size={18} aria-hidden="true" />
        {badge && (
          <span className="nav-bell-badge" aria-hidden="true">
            {badge}
          </span>
        )}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="navigator nav-notifications">
          <DialogHeader>
            <DialogTitle>{t.title}</DialogTitle>
            <DialogDescription>{t.lead}</DialogDescription>
          </DialogHeader>
          {items.length === 0 ? (
            <p className="nav-small">{t.empty}</p>
          ) : (
            <>
              {unread > 0 && (
                <div className="nav-actions">
                  <button type="button" className="nav-text-button" onClick={() => void read()}>
                    {t.readAll}
                  </button>
                </div>
              )}
              <ul className="nav-notification-list">
                {items.map((n) => {
                  const w = notificationWords(n);
                  return (
                    <li
                      key={n.id}
                      className={`nav-notification nav-notification-${n.level}${n.read ? "" : " unread"}`}
                    >
                      <div>
                        <strong>{w.title}</strong>
                        {!n.read && <span className="nav-pill warn">{t.unreadMark}</span>}
                        {w.text && <p className="nav-small">{w.text}</p>}
                        {DATED.has(n.kind) && (
                          <small className="nav-notification-date">{dayWords(n.date)}</small>
                        )}
                      </div>
                      <button type="button" className="nav-secondary" onClick={() => openItem(n)}>
                        {w.action}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
