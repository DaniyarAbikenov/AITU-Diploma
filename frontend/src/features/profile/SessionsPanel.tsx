import { localeOf } from "@/shared/i18n/lang";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LogOut, Monitor, ShieldOff } from "lucide-react";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { signOut } from "@/shared/lib/auth";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";
import { Loading } from "@/shared/ui/kit";

const t = ru.prof;
const when = (iso: string) =>
  new Date(iso).toLocaleString(localeOf(), {
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
  });

/** Where the person is signed in: every live session, ending one, ending the others, leaving everywhere. */
export function SessionsPanel() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["sessions"], queryFn: api.sessions });
  const refresh = () => qc.invalidateQueries({ queryKey: ["sessions"] });
  const end = useMutation({ mutationFn: api.endSession, onSuccess: refresh });
  const others = useMutation({ mutationFn: api.endOtherSessions, onSuccess: refresh });
  const all = useMutation({
    mutationFn: api.endAllSessions,
    onSuccess: async () => {
      await signOut();
      qc.clear();
      window.location.href = "/";
    },
  });
  const rows = list.data ?? [];
  return (
    <Panel title={t.sessionsTitle}>
      <p className="nav-small">{t.sessionsText}</p>
      {list.isPending ? (
        <Loading rows={2} h={44} />
      ) : !rows.length ? (
        <p className="nav-small">{t.sessionsEmpty}</p>
      ) : (
        <div className="nav-live-list">
          {rows.map((s) => (
            <div className="nav-live-row" key={s.id}>
              <div>
                <strong>
                  <Monitor size={16} aria-hidden="true" /> {s.device ?? t.sessionUnknown}
                </strong>{" "}
                {s.current && <span className="nav-pill ok">{t.sessionThis}</span>}
                <p className="nav-small">{t.sessionSince(when(s.createdAt))}</p>
              </div>
              {!s.current && (
                <button
                  className="nav-secondary"
                  disabled={end.isPending}
                  aria-label={`${t.sessionEnd}: ${s.device ?? t.sessionUnknown}`}
                  onClick={async () => (await confirmed(t.sessionEndConfirm)) && end.mutate(s.id)}
                >
                  {t.sessionEnd}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      <div className="nav-actions">
        {rows.length > 1 && (
          <button
            className="nav-secondary"
            disabled={others.isPending}
            onClick={async () => (await confirmed(t.endOthersConfirm)) && others.mutate()}
          >
            <ShieldOff size={16} /> {t.endOthers}
          </button>
        )}
        <button
          className="nav-secondary nav-danger"
          disabled={all.isPending}
          onClick={async () => (await confirmed(t.endAllConfirm)) && all.mutate()}
        >
          <LogOut size={16} /> {t.endAll}
        </button>
      </div>
      <FormError error={list.error || end.error || others.error || all.error} />
    </Panel>
  );
}
