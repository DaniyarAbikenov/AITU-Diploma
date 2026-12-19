import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, MapPin, Pencil, Trash2 } from "lucide-react";
import { api, q } from "@/api/client";
import type { Account, IncomeSource, MoneyPlan, SavingsStart } from "@/api/types";
import { CityPicker } from "@/components/navigator/CityPicker";
import { PublicFrame } from "@/components/navigator/PublicFrame";
import { AssetForm, AssetRows } from "@/components/navigator/live/AssetsPanel";
import { GoalForm } from "@/components/navigator/live/GoalForm";
import { AccountEditForm, AccountWays } from "@/components/navigator/live/AccountWays";
import { AccountDeleteDialog } from "@/components/navigator/live/AccountDelete";
import { IconAction } from "@/components/navigator/live/IconAction";
import { OrphanOperations } from "@/components/navigator/live/OrphanOperations";
import { IncomeDialog } from "@/components/navigator/live/LivePlanPayments";
import { NeedsPanel } from "@/components/navigator/live/MoneyPlan";
import { IncomesPanel, ObligationsPanel } from "@/components/navigator/live/LivePayments";
import { openAddress } from "@/components/navigator/url-state";
import { money, moneyIn } from "@/components/navigator/model";
import { bankName, ru } from "@/i18n/ru";
import { track, trackScreen } from "@/lib/analytics";
import { updateSession, useSession } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { todayIn } from "@/lib/safe-to-spend";

export const Route = createFileRoute("/onboarding")({
  head: () => ({
    meta: [
      { title: "Настройка — Financial Life Navigator" },
      {
        name: "description",
        content:
          "Счета, доходы, платежи, имущество и цели за пять минут, без выписок. Первое число «можно тратить в день» в конце.",
      },
    ],
  }),
  component: Onboarding,
});

const t = ru.onboarding;
const [CITY, ACCOUNTS, INCOME, PAYMENTS, EVERYDAY, ASSETS, GOALS, RESULT] = [
  0, 1, 2, 3, 4, 5, 6, 7,
];
const STEP_NAMES = [
  "city",
  "accounts",
  "income",
  "payments",
  "everyday",
  "assets",
  "goals",
  "result",
];

/** A step of the setup: any step can be skipped, and any step can be opened again from the list on top. */
function Step({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  return (
    <section className="nav-panel">
      <h1>{title}</h1>
      <p className="nav-small">{text}</p>
      {children}
    </section>
  );
}

function Onboarding() {
  const session = useSession();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [step, setStep] = useState(CITY);
  const [city, setCity] = useState(session?.user.city ?? "Алматы");
  const [toast, setToast] = useState("");
  const [editingAccount, setEditingAccount] = useState<string | null>(null);
  const [removingAccount, setRemovingAccount] = useState<Account | null>(null);
  const [editingIncome, setEditingIncome] = useState<IncomeSource | "new" | null>(null);
  useEffect(() => {
    if (session === null) navigate({ to: "/register" });
    // the setup runs once, after sign-up: whoever has finished it (or already has data) goes to the app
    else if (session?.onboarded) navigate({ to: "/navigator" });
  }, [session, navigate]);
  const running = !!session && !session.onboarded;
  useEffect(() => {
    if (running) trackScreen(`onboarding-${STEP_NAMES[step]}`);
  }, [running, step]);
  const signedIn = session !== null;
  const on = { enabled: signedIn, retry: false } as const;
  const me = useQuery({ ...q.me, ...on }),
    accounts = useQuery({ ...q.accounts, ...on }),
    income = useQuery({ ...q.income, ...on }),
    obligations = useQuery({ ...q.obligations, ...on }),
    assets = useQuery({ ...q.assets, ...on }),
    goals = useQuery({ ...q.goals, ...on }),
    plan = useQuery({ ...q.moneyPlan, ...on }),
    reserve = useQuery({ ...q.explain("reserve_days"), enabled: signedIn && step === RESULT }),
    savings = useQuery({ ...q.savingsStart, enabled: signedIn && step === RESULT });
  const today = me.data?.pinnedToday ?? todayIn(me.data?.timezone || "Asia/Almaty");
  const saveCity = useMutation({
    mutationFn: () => api.updateMe({ city }),
    onSuccess: (u) => {
      qc.setQueryData(["me"], u);
      updateSession({ user: { city } });
      setStep(ACCOUNTS);
    },
  });
  const finish = (to?: string) => {
    track("onboarding_finish", { how: step === RESULT ? "completed" : "skipped" });
    updateSession({ onboarded: true });
    void Promise.resolve(navigate({ to: "/navigator" })).then(() => to && openAddress(to));
  };
  // accounts created by a statement import are still unconfirmed proposals, but they are the step done too
  const known = (accounts.data ?? []).filter((a) => a.balanceKnown !== false);
  const incomes = (income.data ?? []).filter((i) => !i.rejected);
  const counts = [
    1,
    known.length,
    incomes.length,
    (obligations.data ?? []).filter((o) => !o.rejected).length,
    plan.data?.needs.length ?? 0,
    (assets.data ?? []).length,
    (goals.data ?? []).length,
  ];
  const nav = (last = false) => (
    <div className="nav-actions">
      <button className="nav-primary" onClick={() => setStep(step + 1)}>
        {last ? t.next : counts[step] ? t.next : t.skip}
      </button>
      <button className="nav-secondary" onClick={() => setStep(step - 1)}>
        {t.back}
      </button>
      {!counts[step] && <span className="nav-small">{t.later}</span>}
    </div>
  );
  return (
    <PublicFrame
      actions={
        <button className="nav-text-button" onClick={() => finish()}>
          {t.skipAll}
        </button>
      }
    >
      <div className="nav-public-wide">
        <ol className="nav-steps" aria-label="Шаги">
          {t.steps.map((s, i) => (
            <li key={s} className={i === step ? "active" : counts[i] && i !== RESULT ? "done" : ""}>
              <button
                type="button"
                className="nav-text-button"
                aria-current={i === step ? "step" : undefined}
                onClick={() => setStep(i)}
              >
                <span>{counts[i] && i !== step && i !== RESULT ? <Check size={13} /> : i + 1}</span>
                {s}
              </button>
            </li>
          ))}
        </ol>
        {step === CITY && (
          <section className="nav-panel">
            <MapPin aria-hidden />
            <h1>{ru.pub.cityTitle(session?.user.name)}</h1>
            <p className="nav-small">{ru.pub.cityText}</p>
            <p className="nav-small">{t.eta}</p>
            <CityPicker value={city} onChange={setCity} />
            <button
              className="nav-primary"
              disabled={saveCity.isPending}
              onClick={() => saveCity.mutate()}
            >
              {t.next}
            </button>
            {saveCity.isError && (
              <p className="nav-error" role="alert">
                {saveCity.error.message}
              </p>
            )}
          </section>
        )}
        {step === ACCOUNTS && (
          <>
            <Step title={t.accountsTitle} text={t.accountsText}>
              {(accounts.data ?? []).length ? (
                <div className="nav-live-list">
                  {(accounts.data ?? []).map((a) => (
                    <div className="nav-live-row" key={a.id}>
                      {editingAccount === a.id ? (
                        <AccountEditForm
                          a={a}
                          today={today}
                          onDone={() => {
                            setEditingAccount(null);
                            setToast(ru.crud.saved);
                          }}
                          onCancel={() => setEditingAccount(null)}
                        />
                      ) : (
                        <>
                          <span>
                            {bankName(a.bank)} · {a.name}
                            {!a.confirmed && <> · {t.accountFromStatement}</>}
                          </span>
                          <strong>
                            {a.balanceKnown === false
                              ? t.balanceUnknown
                              : moneyIn(a.balance, a.currency)}
                          </strong>
                          <span className="nav-actions">
                            <IconAction
                              icon={Pencil}
                              label={`${ru.accountWays.edit}: ${a.name}`}
                              tip={ru.accountIcons.editTip}
                              onClick={() => setEditingAccount(a.id)}
                            />
                            <IconAction
                              icon={Trash2}
                              variant="danger"
                              align="end"
                              label={`${ru.accountDelete.action}: ${a.name}`}
                              tip={ru.accountDelete.actionTip}
                              onClick={() => setRemovingAccount(a)}
                            />
                          </span>
                        </>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="nav-small">{t.accountsEmpty}</p>
              )}
            </Step>
            {removingAccount && (
              <AccountDeleteDialog
                account={removingAccount}
                accounts={accounts.data ?? []}
                open
                onClose={() => setRemovingAccount(null)}
                onDeleted={(m) => {
                  setToast(m);
                  for (const k of ["accounts", "resilience", "balance", "transactions"])
                    qc.invalidateQueries({ queryKey: [k] });
                }}
              />
            )}
            <OrphanOperations accounts={accounts.data ?? []} notify={setToast} />
            <AccountWays today={today} notify={setToast} balanceRequired />
            {nav()}
          </>
        )}
        {step === INCOME && (
          <>
            <Step title={t.incomeTitle} text={t.incomeText} />
            <IncomesPanel incomes={income.data ?? []} onEdit={setEditingIncome} notify={setToast} />
            <IncomeDialog
              value={editingIncome}
              onClose={() => setEditingIncome(null)}
              onSaved={() => {
                setEditingIncome(null);
                setToast(ru.crud.saved);
              }}
            />
            {nav()}
          </>
        )}
        {step === PAYMENTS && (
          <>
            <Step title={t.paymentsTitle} text={t.paymentsText} />
            <ObligationsPanel obligations={obligations.data ?? []} notify={setToast} />
            {nav()}
          </>
        )}
        {step === EVERYDAY && (
          <>
            <Step title={t.everydayTitle} text={t.everydayText} />
            <NeedsPanel obligations={obligations.data ?? []} notify={setToast} />
            {nav()}
          </>
        )}
        {step === ASSETS && (
          <>
            <Step title={t.assetsTitle} text={t.assetsText}>
              <Added
                count={assets.data?.length}
                add={ru.assets.add}
                list={<AssetRows assets={assets.data ?? []} today={today} notify={setToast} />}
                form={(done, cancel) => (
                  <AssetForm today={today} notify={setToast} onSaved={done} onCancel={cancel} />
                )}
              />
            </Step>
            {nav()}
          </>
        )}
        {step === GOALS && (
          <>
            <Step title={t.goalsTitle} text={t.goalsText}>
              <Added
                count={goals.data?.length}
                add={t.addGoalMore}
                list={(goals.data ?? []).map((g) => (
                  <p key={g.id} className="nav-small">
                    <strong>{g.name}</strong> · {money(g.target)}
                  </p>
                ))}
                form={(done, cancel) => (
                  <GoalForm today={today} notify={setToast} onDone={done} onCancel={cancel} />
                )}
              />
            </Step>
            {nav()}
          </>
        )}
        {step === RESULT && (
          <Result
            plan={plan.data}
            loading={plan.isPending}
            reserveDays={reserve.data?.value ?? null}
            counts={counts}
            go={setStep}
            finish={() => finish()}
            savings={savings.data}
            startSavings={() => finish("/navigator?tab=savings")}
          />
        )}
        {toast && (
          <p className="nav-small" role="status">
            {toast}
          </p>
        )}
      </div>
    </PublicFrame>
  );
}

function Result({
  plan,
  loading,
  reserveDays,
  counts,
  go,
  finish,
  savings,
  startSavings,
}: {
  savings: SavingsStart | undefined;
  startSavings: () => void;
  plan: MoneyPlan | undefined;
  loading: boolean;
  reserveDays: number | null;
  counts: number[];
  go: (s: number) => void;
  finish: () => void;
}) {
  const p = plan?.plan ?? null;
  const missing: [number, string][] = [];
  if (!counts[ACCOUNTS]) missing.push([ACCOUNTS, t.missingAccounts]);
  if (!counts[INCOME]) missing.push([INCOME, t.missingIncome]);
  return (
    <>
      <section className="nav-panel">
        <h1>{t.resultTitle}</h1>
        {loading ? (
          <p className="nav-small">{ru.common.loading}</p>
        ) : p ? (
          <>
            <p className="nav-large">
              {money(p.limitDaily)} <span className="nav-small">{t.perDay}</span>
            </p>
            <p className="nav-small">{t.perDayUntil(formatDate(p.until), p.days)}</p>
            {plan?.liquid != null && (
              <p>
                <strong>{t.reserve}.</strong> {t.reserveText(money(plan.liquid))}
                {reserveDays != null && <> {t.reserveDays(reserveDays)}</>}
              </p>
            )}
            <p className="nav-small">{t.preliminary}</p>
          </>
        ) : (
          <>
            <h2>{t.missingTitle}</h2>
            <p className="nav-small">{t.missingText}</p>
          </>
        )}
        {missing.length > 0 && (
          <ul className="nav-live-list">
            {missing.map(([s, label]) => (
              <li className="nav-live-row" key={s}>
                <span>{label}</span>
                <button className="nav-secondary" onClick={() => go(s)}>
                  {t.goTo} «{ru.onboarding.steps[s]}»
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      {savings?.potential != null && savings.step && (
        // optional, and only with enough months of statements: the screen itself says nothing without them
        <section className="nav-panel">
          <h2>
            {ru.savingsStart.potential} {money(savings.potential)} {ru.savingsStart.perMonth}
          </h2>
          <button type="button" className="nav-secondary" onClick={startSavings}>
            {ru.savingsStart.openStep}
          </button>
        </section>
      )}
      <section className="nav-panel">
        <h2>{t.summary}</h2>
        <ul className="nav-live-list">
          {ru.onboarding.steps.slice(ACCOUNTS, RESULT).map((name, i) => (
            <li className="nav-live-row" key={name}>
              <span>
                {name}: {counts[i + 1] ? t.filled(counts[i + 1]) : t.empty}
              </span>
              <button className="nav-text-button" onClick={() => go(i + 1)}>
                {t.goTo}
              </button>
            </li>
          ))}
        </ul>
      </section>
      <div className="nav-actions">
        <button className="nav-primary" onClick={() => finish()}>
          {t.finish}
        </button>
        <button className="nav-secondary" onClick={() => go(GOALS)}>
          {t.back}
        </button>
      </div>
    </>
  );
}

/**
 * A step that collects several things. The form is open while there is nothing yet; after a save it closes, so the
 * saved line is what the person sees and the same thing is not typed again into an empty form.
 */
function Added({
  count,
  add,
  list,
  form,
}: {
  count: number | undefined;
  add: string;
  list: ReactNode;
  form: (done: () => void, cancel?: () => void) => ReactNode;
}) {
  const [adding, setAdding] = useState(false);
  const close = () => setAdding(false);
  if (!count) return <>{form(close)}</>;
  return (
    <>
      <p className="nav-small">
        <strong>{ru.onboarding.added(count)}</strong>
      </p>
      {list}
      {adding ? (
        form(close, close)
      ) : (
        <button type="button" className="nav-secondary" onClick={() => setAdding(true)}>
          {add}
        </button>
      )}
    </>
  );
}
