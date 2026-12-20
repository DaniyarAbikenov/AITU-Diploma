/** «+3 дня, если отложить X»: how much to put aside for the reserve to grow by `days` days. The inputs are the
 * server's (savings, essential expenses a month); only the step is counted here. */
export function reserveStep(essentialMonth: number | null, days = 3): number | null {
  if (!essentialMonth || essentialMonth <= 0) return null;
  return Math.ceil(((essentialMonth / 30) * days) / 1000) * 1000;
}
