import { useCallback, useEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { MonthStory as Story } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import {
  CARD_MS,
  HOLD_MS,
  SWIPE_CLOSE,
  cardFigure,
  prefersReducedMotion,
} from "@/shared/lib/month-story";
import "./month-story.css";

const t = ru.story;
const TICK_MS = 100;

/**
 * «Итоги месяца» as a story: a column of 390 px over the screen. Taps: the right two thirds go on, the left third
 * back; a hold (or a hidden tab) stops the timer; a swipe down, the cross and Escape close. With reduced motion there
 * is no timer at all. Reaching the last card counts as watching to the end; the timer never closes the window.
 */
export function MonthStory({
  story,
  onClose,
  onSeen,
  onReminder,
}: {
  story: Story;
  onClose: () => void;
  /** `completed`: the last card was reached. */
  onSeen: (completed: boolean) => void;
  onReminder: () => void;
}) {
  const cards = story.cards;
  const last = cards.length - 1;
  const [index, setIndex] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [held, setHeld] = useState(false);
  const [hidden, setHidden] = useState(() => typeof document !== "undefined" && document.hidden);
  const [still] = useState(prefersReducedMotion);
  const press = useRef<{ at: number; y: number } | null>(null);
  const wasHold = useRef(false);
  const reported = useRef(false);

  const go = useCallback(
    (to: number) => {
      setIndex((i) => {
        const next = Math.max(0, Math.min(last, to));
        if (next !== i) setElapsed(0);
        return next;
      });
    },
    [last],
  );

  useEffect(() => {
    const on = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", on);
    return () => document.removeEventListener("visibilitychange", on);
  }, []);

  const running = !still && !held && !hidden && index < last;
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setElapsed((e) => e + TICK_MS), TICK_MS);
    return () => window.clearInterval(id);
  }, [running, index]);
  useEffect(() => {
    if (elapsed >= CARD_MS && index < last) go(index + 1);
  }, [elapsed, index, last, go]);

  useEffect(() => {
    if (index === last && !reported.current) {
      reported.current = true;
      onSeen(true);
    }
  }, [index, last, onSeen]);

  const card = cards[index];
  const figure = cardFigure(card);
  const action = card.key === "step" && card.extra.action === "reminder";

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="nv-story-overlay" />
        <Dialog.Content
          className={`navigator nv-story nv-story-bg-${index % 4}`}
          aria-describedby="nv-story-text"
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") go(index + 1);
            else if (e.key === "ArrowLeft") go(index - 1);
          }}
          onPointerDown={(e) => {
            press.current = { at: Date.now(), y: e.clientY };
            setHeld(true);
          }}
          onPointerUp={(e) => {
            const p = press.current;
            press.current = null;
            setHeld(false);
            if (!p) return;
            wasHold.current = Date.now() - p.at > HOLD_MS;
            if (e.clientY - p.y > SWIPE_CLOSE) onClose();
          }}
          onPointerCancel={() => {
            press.current = null;
            setHeld(false);
          }}
        >
          <Dialog.Title className="nv-story-title">{`${t.dialog}: ${card.title}`}</Dialog.Title>
          <div className="nv-story-bars" aria-hidden="true">
            {cards.map((c, i) => (
              <span key={c.key} className="nv-story-bar">
                <span
                  style={{
                    width: `${i < index || (i === index && (still || index === last)) ? 100 : i === index ? (elapsed / CARD_MS) * 100 : 0}%`,
                  }}
                />
              </span>
            ))}
          </div>
          <p className="nv-story-count">{t.progress(index + 1, cards.length)}</p>
          <button type="button" className="nv-story-close" aria-label={t.close} onClick={onClose}>
            <X size={22} aria-hidden="true" />
          </button>
          <div className="nv-story-zones">
            <button
              type="button"
              className="nv-story-back"
              aria-label={t.back}
              aria-disabled={index === 0}
              onClick={() => !wasHold.current && go(index - 1)}
            />
            <button
              type="button"
              className="nv-story-next"
              aria-label={t.next}
              aria-disabled={index === last}
              onClick={() => !wasHold.current && go(index + 1)}
            />
          </div>
          <div className="nv-story-body" aria-live="polite" aria-atomic="true">
            <h2 className="nv-story-head">{card.title}</h2>
            {figure && <p className="nv-story-figure">{figure}</p>}
            <p id="nv-story-text" className="nv-story-text">
              {card.text}
            </p>
          </div>
          {action && (
            <div className="nv-story-actions" onPointerDown={(e) => e.stopPropagation()}>
              <button type="button" className="nav-primary" onClick={onReminder}>
                {t.reminder}
              </button>
              <button type="button" className="nav-text-button" onClick={onClose}>
                {t.later}
              </button>
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
