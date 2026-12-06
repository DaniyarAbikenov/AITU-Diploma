import type { LiveProps } from "./types";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { AssetsPanel } from "./AssetsPanel";
import { Assets } from "./reserve/Assets";
import { Cushion } from "./reserve/Cushion";
import { DebtPlan } from "./reserve/DebtPlan";
import { Stress } from "./reserve/Stress";
import "./reserve/reserve.css";

/** Запас прочности: the cushion in months, one-button stress scenarios, the debt payoff plan and property liquidity. */
export function LiveReserve({ go, notify, today }: Pick<LiveProps, "go" | "notify" | "today">) {
  const assets = useQuery(q.assets);
  return (
    <>
      <Cushion go={go} />
      <Stress go={go} />
      <DebtPlan go={go} />
      <Assets go={go} />
      <AssetsPanel assets={assets.data ?? []} today={today} notify={notify} />
    </>
  );
}
