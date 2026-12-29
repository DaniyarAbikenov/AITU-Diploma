/** The answer's neighbour on the overview: when the money may run out, the chance of that in 90 days, the debt load
 * and the way into «Что если». Every figure is the server's; a line without its figure is not drawn. */
import { ChevronRight } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { formatDayShort, formatPercent } from "@/shared/lib/format";
import { Skel } from "@/shared/ui/Skel";
import { money } from "@/shared/model/model";
import type { LiveProps } from "@/shared/model/types";

const t = ru.live.home.outlook;
const tone = (level?: string | null) =>
  level === "risk" ? "off" : level === "warn" ? "warn" : "ok";

export function HomeOutlook({
  go,
  chance,
  chanceWaiting = false,
}: {
  go: LiveProps["go"];
  chance: number | null;
  /** The chance is still being counted: its place is held with the other rows. */
  chanceWaiting?: boolean;
}) {
  const radarQ = useQuery(q.radar);
  const dtiQ = useQuery(q.dti);
  const radar = radarQ.data;
  const dti = dtiQ.data?.at(-1);
  // the rows come with their figures: until both answers are here their place is held, so the column does not grow
  const waiting = radarQ.isPending || dtiQ.isPending || chanceWaiting;
  const gap = radar?.gap ?? null;
  const debt = dti?.dti ?? null;
  return (
    <section className="nv-block nv-outlook" aria-label={t.whatIf}>
      <ul className="nv-rows" aria-busy={waiting || undefined}>
        {waiting && (
          <>
            <li className="nv-outlook-row">
              <Skel h={29} w="80%" />
            </li>
            <li className="nv-outlook-row">
              <Skel h={29} w="60%" />
            </li>
            <li className="nv-outlook-row">
              <Skel h={29} w="70%" />
            </li>
          </>
        )}
        {waiting ? null : gap ? (
          <li className={`nv-outlook-row ${gap.level === "deep" ? "is-deep" : "is-gap"}`}>
            <strong>{t.gap(formatDayShort(gap.date), money(gap.about))}</strong>
            <button
              type="button"
              className="nv-link"
              onClick={() => go("forecast", { focus: "forecast-summary" })}
            >
              {t.gapOpen} <ChevronRight size={15} />
            </button>
          </li>
        ) : (
          radar?.ready && <li className="nv-outlook-row">{t.noGap}</li>
        )}
        {!waiting && chance !== null && (
          <li className="nv-outlook-row">{t.chance(`${chance}%`)}</li>
        )}
        {!waiting && debt !== null && (
          <li className="nv-outlook-row">
            <button
              type="button"
              className="nv-link"
              onClick={() => go("payments", { focus: "loans" })}
            >
              {t.debt(formatPercent(debt))}
            </button>
            {dti?.level && (
              <span className={`nav-pill ${tone(dti.level)}`}>{ru.debts.dtiStatus[dti.level]}</span>
            )}
          </li>
        )}
      </ul>
      <button
        type="button"
        className="nav-secondary"
        onClick={() => go("forecast", { focus: "ideas" })}
      >
        {t.whatIf}
      </button>
    </section>
  );
}
