import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { goBack } from "@/lib/pwa";
import { ArrowLeft } from "lucide-react";
import { q } from "@/api/client";
import type { Explain, ExplainInput, ExplainRef } from "@/api/types";
import { Loading } from "@/components/kit";
import { ru } from "@/i18n/ru";
import {
  devLogsOn,
  logToText,
  valueText,
  type CalcLogStep,
  type CalcLogTree,
} from "@/lib/calc-log";
import { formatDate } from "@/lib/format";
import type { Tab } from "../model";
import { DayButton } from "../screens/DayButton";
import { Panel, ViewTabs } from "../shared";
import { explainFromUrl } from "../url-state";
import { amountText } from "./format";
import "./explain.css";

const t = ru.explain;
/** The view that holds the object behind a line: where the user can see and change it. */
const TARGET: Record<ExplainRef["type"], Tab> = {
  account: "profile",
  need: "profile",
  setting: "profile",
  obligation: "payments",
  income: "payments",
  planned: "payments",
  goal: "goals",
  transaction: "transactions",
  asset: "profile",
};

function Ref({
  r,
  go,
  children,
}: {
  r: ExplainRef | null;
  go: (t: Tab) => void;
  children: string;
}) {
  if (!r) return <>{children}</>;
  if (r.type === "transaction" && r.date) return <DayButton date={r.date}>{children}</DayButton>;
  return (
    <button type="button" className="nx-ref" onClick={() => go(TARGET[r.type])}>
      {children}
    </button>
  );
}

function Line({ x, e, go }: { x: ExplainInput; e: Explain; go: (t: Tab) => void }) {
  return (
    <li className="nx-line">
      <span className="nx-op" aria-hidden="true">
        {x.op === "plus" ? "+" : x.op === "minus" ? "−" : "·"}
      </span>
      <span>
        <Ref r={x.ref} go={go}>
          {x.label}
        </Ref>
        {x.date && <> · {formatDate(x.date, true)}</>}
      </span>
      <b>{x.text ?? amountText(x.amount, x.unit, e.currency)}</b>
      {x.note && <small className="nx-note">{x.note}</small>}
      {x.items.length > 0 && (
        <ul className="nx-items">
          {x.items.map((i, n) => (
            <li key={n}>
              <span>
                <Ref r={i.ref} go={go}>
                  {i.label}
                </Ref>
                {i.date && <> · {formatDate(i.date)}</>}
                {i.note && <small>{i.note}</small>}
              </span>
              {i.amount !== null && <b>{amountText(i.amount, x.unit, e.currency)}</b>}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function LogStep({ s }: { s: CalcLogStep }) {
  const inputs = Object.entries(s.inputs ?? {});
  const fx = Object.entries(s.fx ?? {});
  return (
    <li className="nx-log-step">
      <div className="nx-log-head">
        <code>{s.name}</code>
        {s.output !== undefined && <b>{valueText(s.output)}</b>}
        {s.source && <small className="nx-log-src">{s.source}</small>}
        {s.ms !== undefined && <small className="nx-log-ms">{s.ms} мс</small>}
      </div>
      {s.note && <small className="nx-note">{s.note}</small>}
      {(inputs.length > 0 || (s.rules?.length ?? 0) > 0 || fx.length > 0) && (
        <details>
          <summary>
            {t.logInputs}: {inputs.length}
          </summary>
          <ul className="nx-log-inputs">
            {inputs.map(([k, v]) => (
              <li key={k}>
                {k}: <code>{valueText(v.value)}</code>{" "}
                <small className="nx-log-src">{v.source}</small>
              </li>
            ))}
            {s.rules?.map((r) => (
              <li key={r}>
                {t.logRules}: {r}
              </li>
            ))}
            {fx.map(([c, r]) => (
              <li key={c}>
                {t.logFx}: {c} = {valueText(r)}
              </li>
            ))}
          </ul>
        </details>
      )}
      {s.steps && s.steps.length > 0 && (
        <ol className="nx-log">
          {s.steps.map((c, n) => (
            <LogStep key={n} s={c} />
          ))}
        </ol>
      )}
    </li>
  );
}

/** The calculation log (development only): the tree of steps and a way to copy it as text. */
function LogPanel({ log }: { log: CalcLogTree | undefined }) {
  const [copied, setCopied] = useState(false);
  if (!log) return <p>{t.logEmpty}</p>;
  const copy = () =>
    void navigator.clipboard?.writeText(logToText(log)).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  return (
    <>
      <p className="nx-meta">
        {t.logMeta(log.today, log.timezone, log.ms)} · {t.version(log.calcVersion)}
      </p>
      <button type="button" className="nav-secondary" onClick={copy}>
        {copied ? t.logCopied : t.logCopy}
      </button>
      <ol className="nx-log">
        {log.steps.map((s, n) => (
          <LogStep key={n} s={s} />
        ))}
      </ol>
    </>
  );
}

/** «Откуда это число»: the inputs of one figure, each with a way to the object it came from. */
export function ExplainView({
  go,
  number,
}: {
  go: (t: Tab) => void;
  /** Given when shown in a window: the number to explain, instead of the one in the address. */
  number?: { id: string; ref: string | null };
}) {
  const target = number ?? explainFromUrl();
  const [logs] = useState(devLogsOn);
  const [view, setView] = useState<"calc" | "log">("calc");
  const {
    data: e,
    isPending,
    error,
  } = useQuery({
    ...q.explain(target?.id ?? "-", target?.ref, logs),
    enabled: !!target,
  });
  const back = !number && (
    <button type="button" className="nav-text-button nx-back" onClick={() => goBack("/navigator")}>
      <ArrowLeft size={16} /> {t.back}
    </button>
  );
  if (!target)
    return (
      <Panel>
        {back}
        <p>{t.unknown}</p>
      </Panel>
    );
  if (isPending)
    return (
      <Panel>
        {back}
        <Loading />
      </Panel>
    );
  if (error || !e)
    return (
      <Panel>
        {back}
        <p role="alert">{error?.message ?? ru.common.loadError}</p>
      </Panel>
    );
  const tabs = logs && (
    <ViewTabs
      label={t.where}
      idPrefix="nx"
      value={view}
      onChange={setView}
      tabs={[
        { id: "calc", label: t.tabCalc },
        { id: "log", label: t.tabLog },
      ]}
    />
  );
  if (logs && view === "log")
    return (
      <Panel>
        {back}
        {tabs}
        <div id="nx-panel" role="tabpanel">
          <LogPanel log={e.log} />
        </div>
      </Panel>
    );
  return (
    <>
      <Panel>
        {back}
        {tabs}
        <div className="nx-head">
          <h2>
            {e.title}
            {e.subject && <> · {e.subject}</>}
          </h2>
          {e.missing.length === 0 && (
            <p className="nx-value">{amountText(e.value, e.unit, e.currency)}</p>
          )}
          <p className="nx-meta">
            {t.meta(formatDate(e.asOf, true))} · {t.version(e.calcVersion)}
          </p>
        </div>
        {e.missing.length > 0 && (
          <div className="nx-missing">
            <p>{t.notCounted}</p>
            {e.how.length > 0 && (
              <>
                <strong>{t.how}</strong>
                <ul>
                  {e.how.map((h) => (
                    <li key={h}>{h}</li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
        <section className="nx-section">
          <h3>{t.formula}</h3>
          <p>{e.formula}</p>
        </section>
      </Panel>
      {e.inputs.length > 0 && (
        <Panel title={t.parts}>
          <ul className="nx-lines">
            {e.inputs.map((x) => (
              <Line key={x.key} x={x} e={e} go={go} />
            ))}
          </ul>
          {e.steps.length > 0 && (
            <section className="nx-section">
              <h3>{t.steps}</h3>
              <ol className="nx-lines">
                {e.steps.map((s, n) => (
                  <li key={n} className="nx-line">
                    <span className="nx-op">{n + 1}</span>
                    <span>
                      {s.label}
                      {s.expr && <small className="nx-note"> {s.expr}</small>}
                    </span>
                    <b>{s.text ?? amountText(s.amount, s.unit, e.currency)}</b>
                  </li>
                ))}
              </ol>
            </section>
          )}
          {e.notes.length > 0 && (
            <section className="nx-section">
              <h3>{t.notes}</h3>
              <ul>
                {e.notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </section>
          )}
        </Panel>
      )}
      <Panel title={t.sources}>
        <ul>
          {e.sources.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </Panel>
    </>
  );
}
