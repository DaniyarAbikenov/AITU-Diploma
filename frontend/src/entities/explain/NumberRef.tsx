import { useState, type MouseEvent, type ReactNode } from "react";
import * as HoverCard from "@radix-ui/react-hover-card";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { explainHref } from "@/shared/routing/url-state";
import { useOpenExplain } from "./context";
import { amountText } from "./format";
import "./explain.css";

const t = ru.explain;

/**
 * A figure that explains itself, like a link in an encyclopedia: hover or focus shows the card (formula, inputs and
 * date), a click opens «Откуда это число» with the inputs and the objects behind them. The text of the figure
 * stays the caller's: the card only describes it. Outside the working mode it is plain text.
 */
export function NumberRef({
  id,
  refId,
  children,
}: {
  id: string;
  /** The object a per-object number belongs to (account, goal). */
  refId?: string | null;
  children: ReactNode;
}) {
  const open = useOpenExplain();
  const [shown, setShown] = useState(false);
  if (!open) return <>{children}</>;
  const go = (e: MouseEvent) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)
      return; // a new tab or window keeps the real address
    e.preventDefault();
    setShown(false);
    open(id, refId);
  };
  return (
    <HoverCard.Root openDelay={250} closeDelay={120} open={shown} onOpenChange={setShown}>
      <HoverCard.Trigger asChild>
        <a className="num-ref" href={explainHref(id, refId)} onClick={go}>
          {children}
          <span className="sr-only"> — {t.where}</span>
        </a>
      </HoverCard.Trigger>
      <HoverCard.Portal>
        <HoverCard.Content
          className="num-card"
          side="bottom"
          align="start"
          sideOffset={8}
          collisionPadding={12}
        >
          <Card id={id} refId={refId} enabled={shown} onOpen={go} href={explainHref(id, refId)} />
        </HoverCard.Content>
      </HoverCard.Portal>
    </HoverCard.Root>
  );
}

function Card({
  id,
  refId,
  enabled,
  onOpen,
  href,
}: {
  id: string;
  refId?: string | null;
  enabled: boolean;
  onOpen: (e: MouseEvent) => void;
  href: string;
}) {
  const { data, isPending, error } = useQuery({ ...q.explain(id, refId), enabled });
  if (isPending) return <p className="num-card-note">{ru.common.loading}</p>;
  if (error || !data)
    return (
      <p className="num-card-note" role="alert">
        {error?.message ?? ru.common.loadError}
      </p>
    );
  return (
    <div className="num-card-body">
      <p className="num-card-title">
        {data.title}
        {data.subject && <span> · {data.subject}</span>}
      </p>
      {data.missing.length ? (
        <p className="num-card-note">{t.notCounted}</p>
      ) : (
        <>
          <p className="num-card-value">{amountText(data.value, data.unit, data.currency)}</p>
          <p className="num-card-note">{data.summary}</p>
          <ul className="num-card-inputs">
            {data.inputs
              .filter((x) => x.op !== "info" && x.amount !== null)
              .map((x) => (
                <li key={x.key}>
                  <span>
                    {x.op === "minus" ? "− " : "+ "}
                    {x.label}
                  </span>
                  <b>{amountText(x.amount, x.unit, data.currency)}</b>
                </li>
              ))}
          </ul>
        </>
      )}
      <p className="num-card-meta">{t.meta(formatDate(data.asOf, true))}</p>
      <a className="num-card-link" href={href} onClick={onOpen}>
        {t.where} →
      </a>
    </div>
  );
}
