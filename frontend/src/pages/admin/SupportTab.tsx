import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatDateTime as when } from "@/shared/lib/format";
import { crmApi } from "@/shared/api/support";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { rolesRu } from "@/shared/i18n/ru-admin";

const t = rolesRu.crm.support;
const FILTERS = ["waiting", "", "answered", "solved", "closed", "chatting"] as const;

/** Conversations of the support chat: what people wrote, what the bot answered, and the reply to their e-mail. */
export function SupportTab() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<string>("waiting");
  const [open, setOpen] = useState<number | null>(null);
  const [reply, setReply] = useState("");
  const list = useQuery({
    queryKey: ["admin", "support", filter],
    queryFn: () => crmApi.threads(filter),
    refetchInterval: 30_000,
  });
  const detail = useQuery({
    queryKey: ["admin", "support", "one", open],
    queryFn: () => crmApi.thread(open!),
    enabled: open !== null,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin"] });
  const send = useMutation({
    mutationFn: () => crmApi.reply(open!, reply.trim()),
    onSuccess: () => {
      setReply("");
      void refresh();
    },
  });
  const status = useMutation({
    mutationFn: (s: "open" | "closed") => crmApi.setStatus(open!, s),
    onSuccess: refresh,
  });
  const th = detail.data?.thread;
  return (
    <>
      <Panel title={rolesRu.admin.tabs.support}>
        <div className="adm-tabs" role="tablist">
          {FILTERS.map((f) => (
            <button
              key={f}
              role="tab"
              aria-selected={filter === f}
              className="nav-secondary"
              onClick={() => setFilter(f)}
            >
              {t.filters[f]}
            </button>
          ))}
        </div>
        {list.data?.length === 0 && <p className="nav-small">{t.empty}</p>}
        <div className="adm-scroll">
          <table className="adm-table">
            <tbody>
              {(list.data ?? []).map((r) => (
                <tr key={r.id}>
                  <td>
                    <button className="nav-text-button" onClick={() => setOpen(r.id)}>
                      {r.preview || "…"}
                    </button>
                  </td>
                  <td>{r.email ?? r.userEmail ?? t.guest}</td>
                  <td>{t.status[r.status] ?? r.status}</td>
                  <td>{when(r.updatedAt)}</td>
                  <td>{r.unread > 0 ? `${t.unread}: ${r.unread}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <FormError error={list.error} />
      </Panel>
      {th && detail.data && (
        <Panel title={`${t.email}: ${th.email ?? t.guest}`}>
          <p className="nav-small">
            {t.status[th.status] ?? th.status} · {when(th.createdAt)}
            {th.page ? ` · ${t.page}: ${th.page}` : ""}
            {th.userEmail ? ` · ${th.userEmail}` : ""}
          </p>
          <div className="adm-thread">
            {detail.data.messages.map((m) => (
              <p key={m.id} className={`adm-msg adm-msg-${m.role}`}>
                <span className="nav-small">
                  {t.who[m.role]} · {when(m.at)}
                </span>
                <br />
                {m.text}
              </p>
            ))}
          </div>
          {th.email ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (reply.trim()) send.mutate();
              }}
            >
              <label className="nav-field">
                {t.reply}
                <textarea
                  className="adm-json"
                  value={reply}
                  maxLength={1000}
                  onChange={(e) => setReply(e.target.value)}
                />
              </label>
              <p className="nav-small">{t.replyHint}</p>
              <div className="adm-row">
                <button className="nav-primary" disabled={!reply.trim() || send.isPending}>
                  {t.send}
                </button>
                <button
                  type="button"
                  className="nav-secondary"
                  onClick={() => status.mutate(th.status === "closed" ? "open" : "closed")}
                >
                  {th.status === "closed" ? t.reopen : t.close}
                </button>
              </div>
            </form>
          ) : (
            <p className="nav-small">{t.noEmail}</p>
          )}
          <FormError error={send.error || status.error || detail.error} />
        </Panel>
      )}
    </>
  );
}
