import { useId, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { ru } from "@/shared/i18n/ru";
import { nb } from "./nb";

/** «Частые ситуации»: one situation at a time, chosen by the chips or by the arrows; every one says how it is done. */
export function Situations() {
  const t = ru.landingStory;
  const [i, setI] = useState(0);
  const id = useId();
  const n = t.cases.length;
  const c = t.cases[i];
  const go = (to: number) => setI((to + n) % n);
  return (
    <section className="lp-cases" aria-labelledby={`${id}-h`}>
      <div className="lp-cases-head">
        <div>
          <p className="lp-kicker">{t.casesKicker}</p>
          <h2 id={`${id}-h`}>{t.casesTitle}</h2>
          <p className="lp-lede">{t.casesSub}</p>
        </div>
        <div className="lp-arrows">
          <span aria-hidden="true">
            {i + 1} / {n}
          </span>
          <button type="button" onClick={() => go(i - 1)} aria-label={t.casesPrev}>
            <ChevronLeft size={20} aria-hidden="true" />
          </button>
          <button type="button" onClick={() => go(i + 1)} aria-label={t.casesNext}>
            <ChevronRight size={20} aria-hidden="true" />
          </button>
        </div>
      </div>
      <div className="lp-chips" role="tablist" aria-label={t.casesList}>
        {t.cases.map((x, k) => (
          <button
            key={x.tab}
            type="button"
            role="tab"
            id={`${id}-t${k}`}
            aria-selected={k === i}
            aria-controls={`${id}-p`}
            tabIndex={k === i ? 0 : -1}
            onClick={() => setI(k)}
            onKeyDown={(e) => {
              if (e.key === "ArrowRight") go(i + 1);
              else if (e.key === "ArrowLeft") go(i - 1);
              else return;
              e.preventDefault();
              document
                .getElementById(`${id}-t${(i + (e.key === "ArrowRight" ? 1 : n - 1)) % n}`)
                ?.focus();
            }}
          >
            {x.tab}
          </button>
        ))}
      </div>
      <div className="lp-case" role="tabpanel" id={`${id}-p`} aria-labelledby={`${id}-t${i}`}>
        <div>
          <h3>{nb(c.title)}</h3>
          <p className="lp-label">{t.howTo}</p>
          <ol className="lp-steps">
            {c.steps.map((s) => (
              <li key={s}>{nb(s)}</li>
            ))}
          </ol>
        </div>
        <div className="lp-result">
          <p className="lp-label">{t.result}</p>
          <p className="lp-result-big">{nb(c.big)}</p>
          <p>{nb(c.note)}</p>
        </div>
      </div>
    </section>
  );
}
