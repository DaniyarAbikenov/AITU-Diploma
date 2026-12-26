import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";
import { GoogleIcon } from "@/shared/ui/GoogleIcon";

const t = ru.privacy;
const TITLES: Record<string, string> = { google: "Google" };

/** Other ways in (Google): connect the account the person is in, or disconnect, if another way in remains. */
export function IdentitiesPanel() {
  const qc = useQueryClient();
  const list = useQuery(q.identities);
  const refresh = () => qc.invalidateQueries({ queryKey: ["identities"] });
  const connect = useMutation({
    mutationFn: async (key: string) => {
      const { url } = await api.startIdentity(key);
      window.location.href = url;
    },
  });
  const remove = useMutation({ mutationFn: api.removeIdentity, onSuccess: refresh });
  const available = list.data?.available ?? [];
  const items = list.data?.items ?? [];
  if (!available.length && !items.length) return null;
  const failed =
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("oauth");
  return (
    <Panel title={t.identitiesTitle}>
      <p className="nav-small">{t.identitiesText}</p>
      {failed && (
        <p className="nav-field-error" role="alert">
          {t.identityErrors[failed] ?? t.identityErrors.failed}
        </p>
      )}
      <ul className="nav-list">
        {available.map((key) => {
          const mine = items.find((i) => i.provider === key);
          return (
            <li key={key} className="nav-row">
              <span className="nav-oauth">
                {key === "google" && <GoogleIcon />}
                {TITLES[key] ?? key}
                {mine?.email ? `: ${mine.email}` : ""}
              </span>
              {mine ? (
                <button
                  className="nav-secondary"
                  disabled={remove.isPending}
                  onClick={async () => {
                    if (await confirmed(t.identityRemoveConfirm)) remove.mutate(key);
                  }}
                >
                  {t.identityRemove}
                </button>
              ) : (
                <button
                  className="nav-secondary"
                  disabled={connect.isPending}
                  onClick={() => connect.mutate(key)}
                >
                  {t.identityConnect}
                </button>
              )}
            </li>
          );
        })}
      </ul>
      <FormError error={connect.error || remove.error} />
    </Panel>
  );
}
