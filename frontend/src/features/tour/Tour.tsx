import { track } from "@/shared/lib/analytics";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { ru } from "@/shared/i18n/ru";
import type { Go, Tab } from "@/shared/model/model";
import "./tour.css";

const t = ru.tour;

/** `targets` are tried in order: a screen without data may not have the first one. */
export const TOUR_STEPS: { key: keyof typeof t.steps; tab: Tab; targets: string[] }[] = [
  { key: "add", tab: "home", targets: ['[data-tour="add-operation"]'] },
  { key: "payments", tab: "payments", targets: ['[data-tour="plan-payments"]'] },
  { key: "dates", tab: "dates", targets: ['[data-tour="plan-dates"]'] },
  { key: "scenarios", tab: "forecast", targets: ['[data-tour="plan-forecast"]'] },
  { key: "shortfall", tab: "home", targets: ['[data-tour="indicator-score"]'] },
  { key: "source", tab: "home", targets: [".nav-main .num-ref", '[data-tour="indicators"]'] },
];

type Box = { top: number; left: number; width: number; height: number };
const GAP = 12;
const PAD = 6;
const PHONE = 650;

/** The first target that is on the screen (the phone hides some controls of the wide screen and has its own). */
const find = (targets: string[]) => {
  for (const selector of targets) {
    const all = [...document.querySelectorAll<HTMLElement>(selector)];
    const el = all.find((x) => x.getClientRects().length > 0) ?? all[0];
    if (el) return el;
  }
  return null;
};

/** Out of the window, or cut by it while it would fit. */
const hidden = (r: DOMRect) =>
  r.bottom <= 0 ||
  r.top >= window.innerHeight ||
  (r.height < window.innerHeight && (r.top < 0 || r.bottom > window.innerHeight));

/** Follows the element of the step: screens load, the window turns, the page scrolls. */
function useTargetBox(targets: string[]) {
  const [box, setBox] = useState<Box | null>(null);
  useEffect(() => {
    const measure = () => {
      const el = find(targets);
      let r = el?.getBoundingClientRect();
      // the screen behind may still be loading or scrolling to its top: bring the element back until it is in sight
      if (el && r && r.height && hidden(r)) {
        el.scrollIntoView?.({ block: "center", inline: "nearest", behavior: "instant" });
        r = el.getBoundingClientRect();
      }
      const next =
        r && r.width && r.height
          ? { top: r.top, left: r.left, width: r.width, height: r.height }
          : null;
      setBox((prev) => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next));
    };
    measure();
    const timer = setInterval(measure, 150);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      clearInterval(timer);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [targets]);
  return box;
}

/** On a wide screen: under the element, else above it, else at the bottom edge; never outside the window. */
export function cardPosition(
  box: Box | null,
  card: { width: number; height: number },
  view: { width: number; height: number },
) {
  const clamp = (v: number, max: number) => Math.max(GAP, Math.min(v, max - GAP));
  if (!box)
    return {
      top: clamp((view.height - card.height) / 2, view.height - card.height),
      left: clamp((view.width - card.width) / 2, view.width - card.width),
    };
  // A phone: the card stays at one edge, opposite the element, and does not follow its small movements.
  if (view.width <= PHONE)
    return {
      top:
        box.top + box.height / 2 > view.height / 2
          ? GAP
          : clamp(view.height - card.height - GAP, view.height - card.height),
      left: clamp((view.width - card.width) / 2, view.width - card.width),
    };
  const below = box.top + box.height + PAD + GAP,
    above = box.top - PAD - GAP - card.height;
  const top =
    below + card.height <= view.height - GAP
      ? below
      : above >= GAP
        ? above
        : view.height - card.height - GAP;
  return {
    top: clamp(top, view.height - card.height),
    left: clamp(box.left, view.width - card.width),
  };
}

/** A short walk over the interface: it points at places and does not explain how anything is computed. */
export function Tour({
  go,
  onClose,
  open = () => true,
}: {
  go: Go;
  onClose: () => void;
  /** A closed section has no step. */
  open?: (tab: Tab) => boolean;
}) {
  const [steps] = useState(() => {
    const shown = TOUR_STEPS.filter((s) => open(s.tab));
    return shown.length ? shown : TOUR_STEPS.slice(0, 1);
  });
  const [index, setIndex] = useState(0);
  const step = steps[index];
  const last = index === steps.length - 1;
  const box = useTargetBox(step.targets);
  const card = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState({ top: GAP, left: GAP });
  const goRef = useRef(go);
  goRef.current = go;
  const opened = useRef<Tab | null>(null);
  useEffect(() => {
    // opening the same view again would only scroll it back to the top
    if (opened.current === step.tab) return;
    opened.current = step.tab;
    goRef.current(step.tab);
  }, [step]);
  useLayoutEffect(() => {
    const el = card.current;
    if (!el) return;
    const next = cardPosition(
      box,
      { width: el.offsetWidth, height: el.offsetHeight },
      { width: window.innerWidth, height: window.innerHeight },
    );
    setPos((prev) => (prev.top === next.top && prev.left === next.left ? prev : next));
  });
  const close = () => {
    track("tour_close", { result: index === steps.length - 1 ? "completed" : "skipped" });
    onClose();
    if (open("home")) goRef.current("home");
  };
  const text = t.steps[step.key];
  return (
    <Dialog.Root open onOpenChange={(open) => !open && close()}>
      <Dialog.Portal>
        <Dialog.Overlay className={`nv-tour-veil${box ? "" : " dim"}`} />
        {box && (
          <div
            className="nv-tour-spot"
            aria-hidden="true"
            style={{
              top: box.top - PAD,
              left: box.left - PAD,
              width: box.width + PAD * 2,
              height: box.height + PAD * 2,
            }}
          />
        )}
        <Dialog.Content
          ref={card}
          className="navigator nv-tour-card"
          style={pos}
          onInteractOutside={(e) => e.preventDefault()}
        >
          <p className="nav-small">{t.step(index + 1, steps.length)}</p>
          <Dialog.Title>{text.title}</Dialog.Title>
          <Dialog.Description>{text.text}</Dialog.Description>
          <div className="nv-tour-actions">
            {!last && (
              <button type="button" className="nav-text-button" onClick={close}>
                {t.skip}
              </button>
            )}
            {index > 0 && (
              <button type="button" className="nav-secondary" onClick={() => setIndex(index - 1)}>
                {t.back}
              </button>
            )}
            <button
              type="button"
              className="nav-primary"
              onClick={() => (last ? close() : setIndex(index + 1))}
            >
              {last ? t.done : t.next}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
