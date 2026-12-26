import { localeOf } from "@/shared/i18n/lang";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send, Unlink } from "lucide-react";
import { api } from "@/shared/api/client";
import type { TelegramTopics } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";

const t = ru.prof;
const POLL_MS = 3000;
const day = (iso: string) =>
  new Date(iso).toLocaleDateString(localeOf(), { day: "numeric", month: "long", year: "numeric" });

/** Connecting the Telegram bot: the button makes a one-time code on the server and opens the bot with it
 * (https://t.me/<bot>?start=<code>). The person confirms in the chat; here the status is polled until it changes.
 * Hidden while the server has no bot. */
export function TelegramPanel() {
  const qc = useQueryClient();
  const [open, setOpen] = useState<{ url: string; until: number } | null>(null);
  const waiting = open !== null && open.until > Date.now();
  const status = useQuery({
    queryKey: ["telegram"],
    queryFn: api.telegram,
    refetchInterval: waiting ? POLL_MS : false,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["telegram"] });
  const link = useMutation({
    mutationFn: api.linkTelegram,
    onSuccess: (l) => {
      setOpen({ url: l.url, until: Date.parse(l.expiresAt) });
      window.open(l.url, "_blank", "noopener"); // a blocked pop-up leaves the link below
    },
  });
  const unlink = useMutation({ mutationFn: api.unlinkTelegram, onSuccess: refresh });
  const topics = useMutation({
    mutationFn: (t: TelegramTopics) => api.setTelegramTopics(t),
    onSuccess: (st) => qc.setQueryData(["telegram"], st),
  });
  const linked = status.data?.linked ?? false;
  useEffect(() => {
    if (linked) setOpen(null);
  }, [linked]);
  useEffect(() => {
    if (!open) return;
    const id = window.setTimeout(() => setOpen(null), Math.max(0, open.until - Date.now()));
    return () => window.clearTimeout(id);
  }, [open]);
  if (!status.data?.configured) return null;
  return (
    <Panel title={t.telegramTitle}>
      <p className="nav-small">{t.telegramText}</p>
      {linked ? (
        <>
          <div className="nav-small" role="group" aria-label={t.telegramTopicsTitle}>
            <strong>{t.telegramTopicsTitle}</strong>
            {(
              [
                ["digestOn", t.telegramDigest],
                ["alertsOn", t.telegramAlerts],
                ["weeklyOn", t.telegramWeekly],
              ] as const
            ).map(([key, label]) => (
              <label className="nav-checkbox" key={key}>
                <input
                  type="checkbox"
                  checked={status.data?.[key] ?? true}
                  disabled={topics.isPending}
                  onChange={(e) => topics.mutate({ [key]: e.target.checked })}
                />{" "}
                {label}
              </label>
            ))}
            <p className="nav-small">{t.telegramQuiet}</p>
          </div>
          <div className="nav-actions">
            {status.data.linkedAt && (
              <span className="nav-pill ok">{t.telegramLinked(day(status.data.linkedAt))}</span>
            )}
            <button
              className="nav-secondary"
              disabled={unlink.isPending}
              onClick={async () => (await confirmed(t.telegramUnlinkConfirm)) && unlink.mutate()}
            >
              <Unlink size={16} aria-hidden="true" /> {t.telegramUnlink}
            </button>
          </div>
        </>
      ) : (
        <div className="nav-actions">
          <button className="nav-primary" disabled={link.isPending} onClick={() => link.mutate()}>
            <Send size={16} aria-hidden="true" /> {t.telegramLink}
          </button>
          {waiting && open && (
            <a className="nav-secondary" href={open.url} target="_blank" rel="noopener noreferrer">
              {t.telegramOpen}
            </a>
          )}
        </div>
      )}
      {waiting && !linked && <p className="nav-small">{t.telegramWaiting}</p>}
      <FormError error={link.error || unlink.error || topics.error} />
    </Panel>
  );
}
