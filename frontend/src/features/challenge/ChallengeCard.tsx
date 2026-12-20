import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { MoneyInput } from "@/shared/ui/money-input";
import { Select } from "@/shared/ui/select";
import { ru } from "@/shared/i18n/ru";
import { enableReminders, type Reminders } from "@/shared/lib/push";
import { dayCount, money } from "@/shared/model/model";
import { Panel, Progress } from "@/shared/ui/shared";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.live.challenge;

/** One category, a limit for seven days, and what it gave (services/challenge.py counts it all). */
export function ChallengeCard({ notify }: { notify?: (m: string) => void }) {
  const data = useQuery(q.challenge);
  const key = useQuery(q.pushKey);
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState<number | null>(null);
  const [reminders, setReminders] = useState<Reminders>("off");
  const done = (m?: string) => () => m && notify?.(m);
  const start = useWrite(
    (x: { category: string; limit: number }) => api.startChallenge(x.category, x.limit),
    done(),
  );
  const stop = useWrite(() => api.stopChallenge(), done());
  const [again, setAgain] = useState(false);
  if (!data.data) return null;
  const c = data.data.current,
    choices = data.data.choices;
  const picked = choices.find((x) => x.category === category) ?? choices[0];
  const asked = limit ?? picked?.suggested ?? null;
  const offer = !c || (c.finished && again);
  return (
    <Panel title={t.title} anchor="challenge">
      {c && !offer && (
        <>
          <p>
            <strong>{c.name}</strong> · {t.spent(money(c.spent), money(c.limit))}
          </p>
          <Progress value={Math.min(100, (c.spent / c.limit) * 100)} label={c.name} />
          {!c.finished && (
            <p className="nav-small">
              {c.spent > c.limit ? t.over : t.daysLeft(dayCount(c.daysLeft))}
            </p>
          )}
          {c.finished && !c.known && <p className="nav-small">{t.waiting}</p>}
          {c.finished && c.known && (
            <p className="nv-challenge-result">
              {c.saved ? (
                <>
                  {t.saved(money(c.saved))}
                  {!!c.reserveDays && `, ${t.reserve(dayCount(c.reserveDays))}`}
                </>
              ) : (
                t.notSaved
              )}
            </p>
          )}
          <div className="nav-actions">
            {c.finished ? (
              <button type="button" className="nav-secondary" onClick={() => setAgain(true)}>
                {t.again}
              </button>
            ) : (
              <button
                type="button"
                className="nav-text-button"
                onClick={() => stop.mutate(undefined)}
              >
                {t.stop}
              </button>
            )}
          </div>
          {reminders !== "off" && <p className="nav-small">{t.reminders[reminders]}</p>}
        </>
      )}
      {offer &&
        (!picked ? (
          <p className="nav-small">{t.empty}</p>
        ) : (
          <>
            <div className="nav-idea-fields">
              <label className="nav-field">
                {t.category}
                <Select
                  value={picked.category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setLimit(null);
                  }}
                >
                  {choices.map((x) => (
                    <option key={x.category} value={x.category}>
                      {x.name}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="nav-field">
                {t.limit}
                <MoneyInput
                  value={asked}
                  onValueChange={(v) => setLimit(v === "" ? null : Number(v))}
                />
              </label>
            </div>
            <p className="nav-small">{t.usual(money(picked.usual))}</p>
            <div className="nav-actions">
              <button
                type="button"
                className="nav-primary"
                disabled={!asked || start.isPending}
                onClick={() => {
                  // the browser asks for permission only on a press: this is the press
                  void enableReminders(key.data?.key).then(setReminders);
                  setAgain(false);
                  start.mutate({ category: picked.category, limit: asked! });
                }}
              >
                {t.start}
              </button>
            </div>
          </>
        ))}
      {start.isError && (
        <p className="nav-error" role="alert">
          {start.error.message}
        </p>
      )}
    </Panel>
  );
}
