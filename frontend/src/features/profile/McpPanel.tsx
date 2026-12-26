import { localeOf } from "@/shared/i18n/lang";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { McpTokenCreated } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";

const t = ru.prof.mcp;
const DEFAULT_SCOPES = ["search_knowledge"]; // nothing about the person is ticked in advance
const day = (iso: string) =>
  new Date(iso).toLocaleDateString(localeOf(), { day: "numeric", month: "long" });
const when = (iso: string) =>
  new Date(iso).toLocaleString(localeOf(), {
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
  });
const url = () => `${window.location.origin}/api/v1/mcp`;
const command = (token: string) =>
  `claude mcp add --transport http navigator ${url()} --header "Authorization: Bearer ${token}"`;

/** Access of outside AI clients (ADR-0013): the person ticks what a client may read and for how long, the token is
 * shown once, every access can be revoked, and the journal names what was asked for (never the questions). Hidden when
 * the server does not offer it. */
export function McpPanel() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["mcp", "tokens"], queryFn: api.mcpTokens, retry: false });
  const calls = useQuery({ queryKey: ["mcp", "calls"], queryFn: api.mcpCalls, retry: false });
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>(DEFAULT_SCOPES);
  const [days, setDays] = useState<30 | 90 | 365>(90);
  const [made, setMade] = useState<McpTokenCreated | null>(null);
  const [copied, setCopied] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["mcp"] });
  const create = useMutation({
    mutationFn: () => api.createMcpToken({ name: name.trim(), scopes, expiresInDays: days }),
    onSuccess: (m) => {
      setMade(m);
      setAdding(false);
      setName("");
      setScopes(DEFAULT_SCOPES);
      return refresh();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: number) => api.revokeMcpToken(id),
    onSuccess: refresh,
  });
  if (list.isError || !list.data) return null;
  const toggle = (id: string, on: boolean) =>
    setScopes((was) => (on ? [...was, id] : was.filter((x) => x !== id)));
  const copy = async (what: string, text: string) => {
    await navigator.clipboard?.writeText(text);
    setCopied(what);
  };
  return (
    <Panel title={t.title} className="nav-mcp">
      <p className="nav-small">{t.text}</p>
      {made && (
        <div role="status">
          <h3>{t.created}</h3>
          <p className="nav-small">{t.shownOnce}</p>
          <p className="nav-small">{t.server}</p>
          <code>{url()}</code>
          <p className="nav-small">{t.token}</p>
          <code>{made.token}</code>
          <div className="nav-actions">
            <button type="button" className="nav-primary" onClick={() => copy("token", made.token)}>
              {t.copyToken}
            </button>
            <button
              type="button"
              className="nav-secondary"
              onClick={() => copy("command", command(made.token))}
            >
              {t.copyCommand}
            </button>
            <button type="button" className="nav-secondary" onClick={() => setMade(null)}>
              {t.done}
            </button>
          </div>
          {copied && <p className="nav-small">{t.copied}</p>}
        </div>
      )}
      <h3>{t.active}</h3>
      {list.data.items.length === 0 ? (
        <p className="nav-small">{t.none}</p>
      ) : (
        <div className="nav-live-list">
          {list.data.items.map((x) => (
            <div className="nav-live-row" key={x.id}>
              <span>
                {x.name}
                <small className="nav-small">
                  {" "}
                  {x.prefix}… · {t.until(day(x.expiresAt))} ·{" "}
                  {x.lastUsedAt ? t.lastUsed(when(x.lastUsedAt)) : t.neverUsed}
                </small>
              </span>
              <button
                type="button"
                className="nav-secondary"
                disabled={revoke.isPending}
                onClick={async () => (await confirmed(t.revokeConfirm)) && revoke.mutate(x.id)}
              >
                {t.revoke}
              </button>
            </div>
          ))}
        </div>
      )}
      {!adding ? (
        <div className="nav-actions">
          <button
            type="button"
            className="nav-primary"
            disabled={list.data.items.length >= list.data.max}
            onClick={() => {
              setAdding(true);
              setMade(null);
            }}
          >
            {t.add}
          </button>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim() && scopes.length) create.mutate();
          }}
        >
          <label className="nav-field">
            <span>{t.name}</span>
            <input
              value={name}
              maxLength={40}
              placeholder={t.namePlaceholder}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <fieldset>
            <legend className="nav-small">{t.scopes}</legend>
            {list.data.scopes.map((s) => (
              <label className="nav-checkbox" key={s.id}>
                <input
                  type="checkbox"
                  checked={scopes.includes(s.id)}
                  onChange={(e) => toggle(s.id, e.target.checked)}
                />{" "}
                {t.tools[s.id] ?? s.title}
              </label>
            ))}
          </fieldset>
          <fieldset>
            <legend className="nav-small">{t.days}</legend>
            {list.data.days.map((d) => (
              <label className="nav-checkbox" key={d}>
                <input
                  type="radio"
                  name="mcp-days"
                  checked={days === d}
                  onChange={() => setDays(d as 30 | 90 | 365)}
                />{" "}
                {t.daysLabel(d)}
              </label>
            ))}
          </fieldset>
          <p className="nav-small">{t.warning}</p>
          <div className="nav-actions">
            <button
              type="submit"
              className="nav-primary"
              disabled={create.isPending || !name.trim() || scopes.length === 0}
            >
              {t.create}
            </button>
            <button type="button" className="nav-secondary" onClick={() => setAdding(false)}>
              {ru.common.cancel}
            </button>
          </div>
        </form>
      )}
      <h3>{t.journal}</h3>
      {calls.data && calls.data.items.length > 0 ? (
        <div className="nav-live-list">
          {calls.data.items.slice(0, 10).map((c) => (
            <div className="nav-live-row" key={c.id}>
              <span>
                {c.token} · {t.toolShort[c.tool ?? c.method] ?? c.tool ?? c.method}
                {!c.ok && ` · ${t.refused}`}
              </span>
              <small className="nav-small">{when(c.createdAt)}</small>
            </div>
          ))}
        </div>
      ) : (
        <p className="nav-small">{t.journalEmpty}</p>
      )}
      <p className="nav-small">{t.journalNote}</p>
      <FormError error={create.error || revoke.error} />
    </Panel>
  );
}
