import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { AppNotification, Notifications } from "@/shared/api/types";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { badgeText, dayWords, notificationWords } from "@/shared/lib/notifications";
import { THREADS, threadOf, type Thread } from "@/shared/lib/savings-feed";
import { FeedCard, quickFeed } from "@/features/payday";
import { PaydayPlanDialog } from "@/features/payday";
import type { Tab } from "@/shared/model/model";
import { parseTarget } from "@/shared/routing/url-state";
import { cardTab } from "@/shared/routing/card-tab";
import { markRead, markUnread } from "@/shared/lib/optimistic-read";

const t = ru.notifications;
const BELL_DELAY_MS = 600;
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
  // the bell is not what the screen is opened for: it asks after the screen's own data, not in the same burst
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setReady(true), BELL_DELAY_MS);
    return () => clearTimeout(timer);
  }, []);
  const list = useQuery({ ...q.notifications, enabled: ready });
  const feed = useQuery({ ...q.feed, enabled: ready });
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState<Thread | null>(null);
  const [planOpen, setPlanOpen] = useState(false);
  const all = list.data?.items ?? [];
  const messages = feed.data?.items ?? [];
  const inThread = (th: Thread) => all.filter((n) => threadOf(n) === th);
  const unreadIn = (th: Thread) =>
    th === "savings" ? (feed.data?.unread ?? 0) : inThread(th).filter((n) => !n.read).length;
  const unread = (list.data?.unread ?? 0) + (feed.data?.unread ?? 0);
  const thread =
    picked ?? THREADS.find((th) => unreadIn(th) > 0) ?? (messages.length ? "savings" : "payments");
  const items = thread === "savings" ? [] : inThread(thread);
  const empty = thread === "savings" ? messages.length === 0 : items.length === 0;
  // «Read» shows its result at once; a refusal puts the items back as they were
  const readAll = () => {
    read();
    void quickFeed(
      qc,
      messages.filter((x) => x.status === "unread"),
      "read",
    );
  };
  const read = (ids?: string[]) => {
    const before = qc.getQueryData<Notifications>(["notifications"]);
    const changed = (before?.items ?? [])
      .filter((n) => !n.read && (!ids || ids.includes(n.id)))
      .map((n) => n.id);
    void qc.cancelQueries({ queryKey: ["notifications"] });
    qc.setQueryData<Notifications>(["notifications"], (d) => d && markRead(d, ids ?? null));
    api.readNotifications(ids).catch(() => {
      qc.setQueryData<Notifications>(["notifications"], (d) => d && markUnread(d, changed));
    });
  };
  const openItem = (n: AppNotification) => {
    setOpen(false);
    if (!n.read) read([n.id]);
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
        <DialogContent
          className="navigator nav-dialog nav-notifications"
          aria-describedby={undefined}
        >
          <DialogHeader>
            <DialogTitle>{t.title}</DialogTitle>
          </DialogHeader>
          <div className="nv-switch" role="group" aria-label={t.threadsLabel}>
            {THREADS.map((th) => (
              <button
                key={th}
                type="button"
                aria-pressed={th === thread}
                onClick={() => setPicked(th)}
              >
                {t.threads[th]}
                {unreadIn(th) > 0 && <span className="nav-thread-count">{unreadIn(th)}</span>}
              </button>
            ))}
          </div>
          {unread > 0 && (
            <div className="nav-actions">
              <button type="button" className="nav-text-button" onClick={readAll}>
                {t.readAll}
              </button>
            </div>
          )}
          {empty ? (
            <p className="nav-small">{t.threadEmpty[thread]}</p>
          ) : thread === "savings" ? (
            <ul className="nav-notification-list">
              {messages.map((m) => (
                <FeedCard
                  key={m.id}
                  message={m}
                  onPlan={() => {
                    setOpen(false);
                    setPlanOpen(true);
                  }}
                  onPayment={(id) => {
                    setOpen(false);
                    go("payments", { focus: id ? `planned-${id}` : "obligations" });
                  }}
                />
              ))}
            </ul>
          ) : (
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
                      {Array.isArray(n.facts.how) && n.facts.how.length > 0 && (
                        <details className="nav-small">
                          <summary>{t.how}</summary>
                          {(n.facts.how as string[]).map((line) => (
                            <p key={line}>{line}</p>
                          ))}
                        </details>
                      )}
                      {DATED.has(n.kind) && (
                        <small className="nav-notification-date">{dayWords(n.date)}</small>
                      )}
                    </div>
                    <div className="nav-notification-actions">
                      <button type="button" className="nav-secondary" onClick={() => openItem(n)}>
                        {w.action}
                      </button>
                      {!n.read && (
                        <button
                          type="button"
                          className="nav-text-button"
                          onClick={() => read([n.id])}
                        >
                          <Check size={14} aria-hidden="true" /> {t.markRead}
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </DialogContent>
      </Dialog>
      <PaydayPlanDialog open={planOpen} onClose={() => setPlanOpen(false)} />
    </>
  );
}
