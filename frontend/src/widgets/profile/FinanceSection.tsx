import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { InsightSettingsPanel } from "@/features/profile";
import { ForecastMacroPanel } from "@/features/profile";
import type { LiveProps } from "@/shared/model/types";
import { SavingsMasks } from "@/features/plan-edit";
import { AssetsPanel } from "@/features/account";
import { AccountWays } from "./AccountWays";
import { OrphanOperations } from "@/features/account";
import { BankReportPanel } from "@/features/profile";
import { AccountRow } from "./AccountRow";

const t = ru.live.profile;

/** Money settings: currency, accounts and cards, what the plan is built from, history of operations. */
export function FinanceSection({ accounts, goals, today, notify }: LiveProps) {
  const assetsQ = useQuery(q.assets);
  const goalOf = new Map(goals.flatMap((g) => (g.accountId ? [[g.accountId, g] as const] : [])));
  return (
    <>
      <Panel anchor="accounts" title={t.accountsTitle}>
        {accounts.length ? (
          <div className="nav-live-list">
            {accounts.map((a) => (
              <AccountRow
                key={a.id}
                a={a}
                all={accounts}
                today={today}
                goal={goalOf.get(a.id) ?? null}
                goals={goals}
                notify={notify}
              />
            ))}
          </div>
        ) : (
          <Missing>{t.noAccounts}</Missing>
        )}
        <OrphanOperations accounts={accounts} notify={notify} />
        <AccountWays today={today} notify={notify} />
        <SavingsMasks notify={notify} />
      </Panel>
      <AssetsPanel assets={assetsQ.data ?? []} today={today} notify={notify} />
      <BankReportPanel />
      <InsightSettingsPanel notify={notify} />
      <ForecastMacroPanel />
    </>
  );
}
