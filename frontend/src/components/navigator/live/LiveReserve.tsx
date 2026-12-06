import type { LiveProps } from "./types";
import { Assets } from "./reserve/Assets";
import { Cushion } from "./reserve/Cushion";
import { DebtPlan } from "./reserve/DebtPlan";
import { Stress } from "./reserve/Stress";
import "./reserve/reserve.css";

/** Запас прочности: the cushion in months, one-button stress scenarios, the debt payoff plan and property liquidity. */
export function LiveReserve({ go, notify }: Pick<LiveProps, "go" | "notify">) {
  return (
    <>
      <Cushion go={go} />
      <Stress go={go} />
      <DebtPlan go={go} />
      <Assets notify={notify} />
    </>
  );
}
