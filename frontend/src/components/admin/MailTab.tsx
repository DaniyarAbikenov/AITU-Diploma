import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi } from "@/api/admin";
import { Panel } from "@/components/navigator/shared";
import { FormError } from "@/components/navigator/live/forms";
import { rolesRu } from "@/i18n/ru-admin";
import { Select } from "@/components/ui/select";

const t = rolesRu.admin;
const m = t.mailT;
const when = (iso: string) => new Date(iso).toLocaleString("ru-RU");

/** Outgoing mail: what is set, the switch, a test letter and the queue. The password is never shown. */
export function MailTab() {
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ["admin", "mail"], queryFn: adminApi.mail });
  const outbox = useQuery({ queryKey: ["admin", "outbox"], queryFn: adminApi.outbox });
  const [to, setTo] = useState("");
  const [lang, setLang] = useState("ru");
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin"] });
  const toggle = useMutation({
    mutationFn: (on: boolean) => adminApi.mailSwitch(on),
    onSuccess: refresh,
  });
  const test = useMutation({ mutationFn: () => adminApi.mailTest(to, lang), onSuccess: refresh });
  const s = status.data;
  return (
    <>
      <Panel title={m.title}>
        {s && (
          <>
            <p>
              {m.state}: <strong>{!s.configured ? m.notSet : s.enabled ? m.on : m.off}</strong>
            </p>
            {s.problems.length > 0 && (
              <>
                <p className="nav-small">{m.problems}:</p>
                <ul className="adm-list">
                  {s.problems.map((p) => (
                    <li key={p}>{p}</li>
                  ))}
                </ul>
              </>
            )}
            {s.host && (
              <p className="nav-small">
                {m.host}:{" "}
                <span className="adm-mono">
                  {s.host}:{s.port}
                </span>{" "}
                ({s.security}) · {m.sender}: <span className="adm-mono">{s.sender}</span> ·{" "}
                {m.login}: {s.login ? m.yes : m.no}
              </p>
            )}
            <p className="nav-small">{m.hint}</p>
            <button
              className="nav-secondary"
              disabled={toggle.isPending || (!s.configured && !s.switch)}
              onClick={() => toggle.mutate(!s.switch)}
            >
              {s.switch ? m.turnOff : m.turnOn}
            </button>
            <p className="nav-small">
              {m.queue}:{" "}
              {Object.entries(s.queue)
                .map(([k, n]) => `${m.queueKinds[k]}: ${n}`)
                .join(" · ")}
            </p>
          </>
        )}
        <FormError error={status.error || toggle.error} />
      </Panel>
      <Panel title={m.testTitle}>
        <p className="nav-small">{m.testHint}</p>
        <form
          className="adm-row"
          onSubmit={(ev) => {
            ev.preventDefault();
            test.mutate();
          }}
        >
          <label className="nav-field">
            {m.to}
            <input type="email" required value={to} onChange={(ev) => setTo(ev.target.value)} />
          </label>
          <label className="nav-field">
            {m.lang}
            <Select value={lang} onChange={(ev) => setLang(ev.target.value)}>
              <option value="ru">Русский</option>
              <option value="en">English</option>
              <option value="kk">Қазақша</option>
            </Select>
          </label>
          <button className="nav-primary" disabled={test.isPending || !s?.configured}>
            {m.send}
          </button>
        </form>
        {test.isSuccess && <p className="nav-small">{m.sent}</p>}
        <FormError error={test.error} />
      </Panel>
      <Panel title={m.outbox}>
        {outbox.data?.length === 0 && <p className="nav-small">{m.outboxEmpty}</p>}
        <div className="adm-scroll">
          <table className="adm-table">
            <thead>
              <tr>
                <th>{t.colWhen}</th>
                <th>{m.colTo}</th>
                <th>{m.colTemplate}</th>
                <th>{m.colStatus}</th>
                <th>{m.colTries}</th>
                <th>{m.colError}</th>
              </tr>
            </thead>
            <tbody>
              {(outbox.data ?? []).map((r) => (
                <tr key={r.id}>
                  <td>{when(r.createdAt)}</td>
                  <td>{r.to}</td>
                  <td className="adm-mono">{r.template}</td>
                  <td>{m.queueKinds[r.status] ?? r.status}</td>
                  <td>{r.attempts}</td>
                  <td>{r.error}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <FormError error={outbox.error} />
      </Panel>
    </>
  );
}
