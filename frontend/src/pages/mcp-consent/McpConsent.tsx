import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { FormError } from "@/features/forms";
import { PublicFrame } from "@/widgets/shell";

const t = ru.prof.mcp;
// what the person ticked in the mockup: nothing about operations in advance
const DEFAULT_SCOPES = [
  "get_spending_limit",
  "get_shortfall_risk",
  "get_month_spending",
  "search_knowledge",
];

const params = () =>
  new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);

/** The window an outside AI client opens when it is added as a connector (ADR-0013, MCP sign-in): who asks, what it may
 * read, for how long. Nothing is redirected to an address the client did not register; the server checks it. */
export function McpConsent() {
  const session = useSession();
  const q = params();
  const clientId = q.get("client_id") ?? "";
  const redirectUri = q.get("redirect_uri") ?? "";
  const state = q.get("state") ?? "";
  const challenge = q.get("code_challenge") ?? "";
  const method = q.get("code_challenge_method") ?? "";
  const signedIn = !!session;
  if (session === null && typeof window !== "undefined") {
    const back = window.location.pathname + window.location.search;
    window.location.replace(`/login?next=${encodeURIComponent(back)}`);
  }
  const client = useQuery({
    queryKey: ["mcp", "oauth-client", clientId, redirectUri],
    queryFn: () => api.mcpOauthClient(clientId, redirectUri),
    enabled: signedIn && !!clientId && !!redirectUri,
    retry: false,
  });
  const list = useQuery({
    queryKey: ["mcp", "tokens"],
    queryFn: api.mcpTokens,
    enabled: signedIn,
    retry: false,
  });
  const [scopes, setScopes] = useState<string[]>(DEFAULT_SCOPES);
  const [days, setDays] = useState<30 | 90 | 365>(90);
  const go = (url: string) => window.location.assign(url);
  const allow = useMutation({
    mutationFn: () =>
      api.mcpOauthApprove({
        clientId,
        redirectUri,
        state,
        codeChallenge: challenge,
        codeChallengeMethod: method,
        scopes,
        expiresInDays: days,
      }),
    onSuccess: (r) => go(r.redirectTo),
  });
  const deny = useMutation({
    mutationFn: () => api.mcpOauthDeny({ clientId, redirectUri, state }),
    onSuccess: (r) => go(r.redirectTo),
  });
  const toggle = (id: string, on: boolean) =>
    setScopes((was) => (on ? [...was, id] : was.filter((x) => x !== id)));
  const body = () => {
    if (!signedIn || client.isPending || list.isPending) {
      if (client.isError || !clientId || !redirectUri) return <p role="alert">{t.oauth.invalid}</p>;
      return <p>{ru.common.loading}</p>;
    }
    if (client.isError || !client.data || !list.data) return <p role="alert">{t.oauth.invalid}</p>;
    return (
      <>
        <h1>{t.oauth.title(client.data.name)}</h1>
        <p className="nav-small">{t.oauth.returnTo(client.data.redirectHost)}</p>
        <fieldset>
          <legend className="nav-small">{t.scopes}</legend>
          {list.data.scopes.map((s) => (
            <label className="nav-checkbox" key={s.id}>
              <input
                type="checkbox"
                checked={scopes.includes(s.id)}
                onChange={(e) => toggle(s.id, e.target.checked)}
              />
              {t.tools[s.id] ?? s.title}
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend className="nav-small">{t.days}</legend>
          {([30, 90, 365] as const).map((d) => (
            <label className="nav-checkbox" key={d}>
              <input type="radio" name="days" checked={days === d} onChange={() => setDays(d)} />
              {t.daysLabel(d)}
            </label>
          ))}
        </fieldset>
        <p className="nav-small">{t.warning}</p>
        <FormError error={allow.error ?? deny.error} />
        <div className="nav-actions">
          <button
            type="button"
            className="nav-primary"
            disabled={scopes.length === 0 || allow.isPending}
            onClick={() => allow.mutate()}
          >
            {t.oauth.allow}
          </button>
          <button
            type="button"
            className="nav-secondary"
            disabled={deny.isPending}
            onClick={() => deny.mutate()}
          >
            {t.oauth.deny}
          </button>
        </div>
      </>
    );
  };
  return (
    <PublicFrame>
      <div className="nav-panel nav-public-card nav-mcp">{body()}</div>
    </PublicFrame>
  );
}
