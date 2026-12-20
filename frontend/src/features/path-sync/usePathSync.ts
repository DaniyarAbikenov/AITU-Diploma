import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { PathSync } from "@/shared/api/types";
import type { Reaction } from "@/shared/lib/navigator-reactions";
import { readAnimations } from "@/shared/lib/navigator-effects";
import { flyXp } from "@/shared/lib/xp-burst";

/** What the companion says about stations that were just passed. */
/** Experience earned by one check: passed stations and daily actions. */
export const gainedXp = (r: PathSync) => [...r.new, ...r.newActions].reduce((a, s) => a + s.xp, 0);

export function reactionForSync(r: PathSync): Reaction | null {
  const xp = gainedXp(r);
  if (r.levelUp) return { kind: "level", title: `Новый уровень: ${r.level}`, text: `+${xp} XP` };
  // a daily action is shown in «Сегодня», it needs no cheering of its own
  if (r.new.length === 0) return null;
  if (r.new.length > 1)
    return { kind: "quest", title: `Станций пройдено: ${r.new.length}`, text: `+${xp} XP` };
  return { kind: "quest", title: "Станция пройдена", text: `${r.new[0].label} · +${xp} XP` };
}

/**
 * Asks the server to check the stations when the working mode opens and whenever the user moves to another view
 * (that is where the actions that pass a station were done). The server pays each station once, so asking often is
 * harmless. A refusal (an operator only reads) is ignored: the path just stays as it is.
 * With the companion hidden or money short the news is a plain toast, not a character.
 */
export function usePathSync({
  enabled,
  tab,
  quiet,
  notify,
}: {
  enabled: boolean;
  tab: string;
  quiet: boolean;
  notify: (message: string) => void;
}) {
  const qc = useQueryClient(),
    [reaction, setReaction] = useState<Reaction | null>(null),
    latest = useRef({ quiet, notify });
  latest.current = { quiet, notify };
  useEffect(() => {
    if (!enabled) return;
    let current = true;
    api
      .syncPath()
      .then((r) => {
        if (!current) return;
        qc.setQueryData(q.path.queryKey, r);
        // after the new figures are on the screen
        if (gainedXp(r) > 0) window.setTimeout(() => flyXp(readAnimations()), 60);
        const said = reactionForSync(r);
        if (!said) return;
        if (latest.current.quiet || r.companionHidden)
          latest.current.notify(`${said.title} · ${said.text}`);
        else setReaction(said);
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [enabled, tab, qc]);
  return { reaction, clear: () => setReaction(null) };
}
