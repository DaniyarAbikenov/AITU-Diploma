import { localeOf } from "@/shared/i18n/lang";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fingerprint, Trash2 } from "lucide-react";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { cancelled, makePasskey, passkeysSupported } from "@/shared/lib/passkeys";
import { isMiniApp } from "@/shared/lib/telegram";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";

const t = ru.prof;
const day = (iso: string) =>
  new Date(iso).toLocaleDateString(localeOf(), { day: "numeric", month: "long", year: "numeric" });

/** Sign-in with Face ID, a fingerprint or the screen lock (passkeys). Hidden while the server has it off. */
export function PasskeyPanel() {
  const qc = useQueryClient();
  const list = useQuery(q.passkeys);
  const refresh = () => qc.invalidateQueries({ queryKey: ["passkeys"] });
  const add = useMutation({
    mutationFn: async () => {
      const { challengeId, options } = await api.passkeyOptions();
      try {
        const credential = await makePasskey(options);
        await api.addPasskey(challengeId, credential, t.passkeyDefaultName);
      } catch (e) {
        if (!cancelled(e)) throw e;
      }
    },
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.removePasskey(id),
    onSuccess: refresh,
  });
  // inside Telegram the sign-in is Telegram's own, and the browser's passkey sheet is not reliable in its window
  if (!list.data?.enabled || isMiniApp()) return null;
  const items = list.data.items ?? [];
  const supported = passkeysSupported();
  return (
    <Panel title={t.passkeyTitle}>
      <p className="nav-small">{t.passkeyText}</p>
      {items.length === 0 ? (
        <p className="nav-small">{t.passkeyNone}</p>
      ) : (
        <ul className="nav-list">
          {items.map((k) => (
            <li key={k.id} className="nav-actions">
              <span>
                {k.name}
                <span className="nav-small">
                  {" · "}
                  {t.passkeyAdded(day(k.createdAt))}
                  {k.lastUsedAt && `, ${t.passkeyUsed(day(k.lastUsedAt))}`}
                </span>
              </span>
              <button
                className="nav-secondary"
                disabled={remove.isPending}
                onClick={async () =>
                  (await confirmed(t.passkeyRemoveConfirm)) && remove.mutate(k.id)
                }
              >
                <Trash2 size={16} aria-hidden="true" /> {t.passkeyRemove}
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="nav-actions">
        {supported ? (
          <button className="nav-primary" disabled={add.isPending} onClick={() => add.mutate()}>
            <Fingerprint size={16} aria-hidden="true" /> {t.passkeyAdd}
          </button>
        ) : (
          <p className="nav-small">{t.passkeyUnsupported}</p>
        )}
      </div>
      <FormError error={add.error || remove.error} />
    </Panel>
  );
}
