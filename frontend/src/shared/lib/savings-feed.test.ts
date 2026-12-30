import { describe, expect, it } from "vitest";
import type { AppNotification, FeedMessage, PaydayPlan } from "@/shared/api/types";
import { feedWords, planTotals, threadOf } from "./savings-feed";

const note = (kind: AppNotification["kind"], target = "payments"): AppNotification => ({
  id: "1",
  kind,
  level: "info",
  date: "2026-12-16",
  target,
  read: false,
  facts: {},
});

describe("savings feed", () => {
  it("sorts the old events into the streams", () => {
    expect(threadOf(note("review"))).toBe("data");
    expect(threadOf(note("import"))).toBe("data");
    expect(threadOf(note("gap_ahead", "home"))).toBe("payments");
    expect(threadOf(note("insight", "profile?section=finance"))).toBe("data");
    expect(threadOf(note("insight", "payments#loans"))).toBe("payments");
  });

  it("says the payday digest in one title and short lines", () => {
    const m: FeedMessage = {
      id: "1",
      kind: "payday_plan",
      level: "info",
      status: "unread",
      createdAt: "2026-12-16",
      facts: {
        received: 200000,
        saved: 15000,
        perDay: 4000,
        until: "2027-01-05",
        heavy: [
          {
            name: "ИПН",
            due: "2027-01-20",
            amount: 15000,
            left: 100000,
            asked: 15000,
            status: "full",
          },
        ],
      },
    };
    const w = feedWords(m);
    expect(w.title).toMatch(/200\s000.*15\s000/);
    expect(w.lines).toHaveLength(2);
    const chance = (facts: object) =>
      feedWords({ ...m, facts: { ...m.facts, chanceUntil: "2027-03-15", ...facts } }).lines.at(-1);
    expect(chance({ chance: 81, chancePlan: 0 })).toBe(
      "До 15 марта денег может не хватить. Риск 81 % при тратах последних 3 месяцев. По плану 0 %.",
    );
    expect(chance({ chance: 81, chancePlan: null })).not.toContain("По плану");
    expect(w.lines[1]).toContain("ИПН");
  });

  it("recounts what stays to live on from the typed amounts", () => {
    const plan = {
      available: 600000,
      mandatory: 100000,
      needs: 48000,
      cushion: 42000,
      days: 16,
      stages: [{ days: 16, until: "2026-11-04", money: 500000, needs: 48000 }],
    } as unknown as PaydayPlan;
    expect(planTotals(plan, [15000, 45000])).toEqual({
      saved: 60000,
      living: 440000,
      perDay: 24875,
      tooMuch: false,
    });
    expect(planTotals(plan, [460000]).tooMuch).toBe(true);
  });

  it("does not spend or put aside money that is still to come", () => {
    const plan = {
      needs: 96000,
      cushion: 84000,
      stages: [
        { days: 6, until: "2026-10-25", money: 30000, needs: 36000 },
        { days: 16, until: "2026-11-04", money: 530000, needs: 96000 },
      ],
    } as unknown as PaydayPlan;
    expect(planTotals(plan, [])).toEqual({
      saved: 0,
      living: 530000,
      perDay: 5000,
      perDayUntil: "2026-10-25",
      perDayLater: 41600,
      tooMuch: false,
    });
    expect(planTotals(plan, [10000]).tooMuch).toBe(true);
  });
});
