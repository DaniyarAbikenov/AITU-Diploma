import type { PartialDict } from "../ru";

export const enM: PartialDict = {
  demoOnlyLive:
    "This section works in «My data» mode: the demo has no data for it. Switch at the top to open it.",
  assets: {
    title: "Property",
    add: "Add property",
    change: "Edit",
    kindLabel: "Type",
    empty: "There is no property yet.",
    kind: { property: "Real estate", vehicle: "Vehicle", other: "Other" },
    name: "Name",
    namePlaceholder: "For example, an apartment in Almaty",
    value: "Valuation, ₸",
    valuedOn: "Valuation date",
    producesIncome: "Brings income (rent)",
    monthlyIncome: "Income per month, ₸",
    encumbered: "Has a lien or mortgage",
    debt: "How much is left to pay, ₸",
    valuedAt: (d: string) => `valued on ${d}`,
    rent: (m: string) => `rent ${m} a month`,
    lien: (m: string) => `lien ${m}`,
    equity: (m: string) => `net of debt ${m}`,
    deleteConfirm: (n: string) => `Delete «${n}»?`,
    capital: "Capital",
    capitalLine: (accounts: string, assets: string, liens: string) =>
      `Accounts ${accounts} + property ${assets} − liens ${liens}`,
    capitalUnknown: "Capital is unknown until a balance is entered for at least one account.",
  },
  incomeKind: {
    label: "Income type",
    salary: "Salary",
    family_help: "Help from relatives",
    rental: "Rent",
    alimony: "Alimony",
    other: "Other",
    familyHint: "Help from relatives counts as income only if you mark it here yourself.",
    alimonyHint: "The limit counts alimony when it has arrived two months in a row.",
  },
  story: {
    banner: (month: string) => `The ${month} summary is ready`,
    bannerText: "A short, calm look at the month: a few cards.",
    open: "View",
    button: "Month summary",
    dialog: "Month summary",
    close: "Close",
    back: "Back",
    next: "Next",
    holdHint: "Hold to pause",
    loading: "Preparing the summary…",
    unavailable:
      "There is no summary for this month yet: more operations or a statement for the whole month are needed.",
    failed: "Could not load the summary. Try again later.",
    progress: (n: number, total: number) => `Card ${n} of ${total}`,
    reminder: "Add a reminder",
    later: "Later",
    reminderDone: "We opened «Plan → Dates»: add the reminder there.",
    noReminder: "Upload a statement for the next month",
  },
  remind: {
    title: "The balance is out of date",
    text: (d: string, n: number) =>
      `The account balances are known as of ${d}: that is ${n} d ago. Enter the current one and the calculation stops being preliminary.`,
    unknown:
      "Some accounts have no balance date. Enter the balance so that the calculation is reliable.",
    account: (name: string) => `Balance of the account «${name}», ₸`,
    save: "Update the balance",
    later: "Remind me tomorrow",
    saved: "The balance is updated",
  },
  report: {
    open: "Report for a bank (PDF)",
    title: "Report for a bank or lender",
    sections: {
      resilience: "Financial resilience",
      income: "Income",
      obligations: "Obligations",
      capital: "Capital",
    },
    build: "Create",
    print: "Print / save as PDF",
    back: "Change contents",
    loading: "Preparing the report…",
    heading: (name: string) => `Financial report: ${name}`,
    onDate: (d: string) => `as of ${d}`,
    dataThrough: (d: string | null) =>
      d ? `Account balances are known as of ${d}.` : "The date of the account balances is unknown.",
    score: "Resilience index",
    pShortfall: "Chance of going negative in 90 days",
    pShortfallSpend: "Chance of going negative in 90 days, by spending",
    pShortfallPlan: "Chance of going negative in 90 days, by the plan",
    runway: "Reserve in months",
    noResilience: "There is too little data to assess resilience yet.",
    monthlyIncome: "Income per month",
    monthlyIncomeLow: "Cautious (lower bound)",
    monthlyPayments: "Payments per month",
    debtLeft: "Debt balance",
    accountsTotal: "Money on accounts",
    assetsTotal: "Property",
    liens: "Liens",
    total: "Capital",
    none: "no data",
    noItems: "No confirmed records.",
    day: (n: number) => `on the ${n}th`,
    generated: (d: string) => `Generated ${d}`,
  },
  accountWays: {
    group: "How to add an account",
    statement: "Upload",
    statementText: "A bank statement: accounts, balances and operations are taken from it.",
    manual: "Add manually",
    manualText: "For cash or an account without a statement.",
    manualRequiredText: "For cash or an account without a statement. The balance is required.",
    back: "Back",
    imported: (n: number) =>
      n ? `Operations added from the statement: ${n}` : "The statement is processed",
    edit: "Edit",
  },
  accountDelete: {
    action: "Delete account",
    actionTip: "Delete the account. If it has operations, you will choose what to do with them.",
    noAccount: "No account",
    title: (name: string) => `Delete the account «${name}»?`,
    hint: "The account disappears from balances, the forecast and the spending limit. This cannot be undone.",
    loading: "Counting what is linked to the account…",
    empty: "The account has no operations, so you can simply delete it.",
    has: (n: number) => `The account has operations: ${n}. Choose what to do with them.`,
    also: (x: { transferLegs: number; imports: number; plannedPayments: number; shares: number }) =>
      [
        x.transferLegs ? `transfers between own accounts: ${x.transferLegs}` : "",
        x.imports ? `statement uploads: ${x.imports}` : "",
        x.plannedPayments
          ? `planned payments from the account: ${x.plannedPayments} (will be left without an account)`
          : "",
        x.shares ? `observers with access: ${x.shares} (access will close)` : "",
      ]
        .filter(Boolean)
        .join(" · "),
    detach: "Keep operations without an account",
    detachText:
      "They stay in history and spending analytics but do not enter any balance, so the limit and forecast do not change. You can link them to an account later.",
    move: "Move to another account",
    moveText:
      "The operations become operations of the chosen account. The account must be in the same currency.",
    moveTo: "Move to account",
    moveNone: "There is no other account in this currency. Add one or choose another option.",
    purge: "Delete together with the account",
    purgeText:
      "The operations disappear from history and analytics. They can be restored only by uploading the statement again.",
    confirmLabel: (n: number) => `To confirm, enter the number of operations: ${n}`,
    confirmHint: "Number of operations",
    confirmWrong: "The number does not match the number of operations.",
    submit: "Delete account",
    cancel: "Cancel",
    done: (n: number, mode: string) =>
      mode === "detach"
        ? `The account is deleted, operations without an account: ${n}`
        : mode === "move"
          ? `The account is deleted, operations moved: ${n}`
          : mode === "delete"
            ? `The account and operations are deleted: ${n}`
            : "The account is deleted",
    orphanTitle: "Operations without an account",
    orphanText: (n: number) =>
      `Operations without an account: ${n}. They are in history and spending analytics but do not enter any balance. Link them to an account if you have one.`,
    attachTo: "Link to an account",
    attach: "Link all operations to the chosen account",
    attachSame: "You can link only to an account in the same currency as the operations.",
    attached: (n: number) => `Operations linked: ${n}`,
  },
  accountIcons: {
    confirm: "Confirm the account",
    confirmTip: "Confirm the account: it will enter balances and the forecast.",
    confirmNeeds: "First enter the account type and balance, then it can be confirmed.",
    edit: "Edit",
    editTip: "Change the bank, name and balance of the account.",
    availability: "Freeze",
    availabilityTip: "Until which date this money cannot be withdrawn",
    move: "Move operations",
    moveTip:
      "Move all operations and statement links to another account if the statement went to the wrong one.",
    moveRun: "Move operations to the chosen account",
  },
  onboarding: {
    steps: ["City", "Accounts", "Income", "Payments", "Everyday", "Property", "Goals", "Summary"],
    skipAll: "Skip the setup",
    eta: "This takes about 5 minutes. Statements are not needed: approximate numbers are enough, you can refine them later.",
    skip: "Skip",
    next: "Next",
    back: "Back",
    later: "You can return to this step later",
    accountsTitle: "Where the money is",
    accountsText:
      "Add accounts, cards and cash with today's balance. The balance updates when you enter it.",
    accountFromStatement: "from a statement, confirm in the profile",
    balanceUnknown: "balance not specified",
    accountsEmpty:
      "There are no accounts yet. Without a balance the «can spend per day» number cannot be calculated.",
    incomeTitle: "Income",
    incomeText:
      "Salary and other regular receipts with dates. If relatives regularly send you part of the money, mark the type «Help from relatives».",
    paymentsTitle: "Mandatory payments",
    paymentsText:
      "Rent, loans, instalments, utilities, subscriptions. Amounts and the payment day are enough.",
    everydayTitle: "Everyday spending",
    everydayText:
      "Food, transport, coffee, small purchases: how much usually goes per day or per month. These amounts count in the daily limit and the reserve, and while statements are few, in the balance forecast too. Do not repeat what is already in payments.",
    assetsTitle: "Property",
    assetsText:
      "Real estate, a car, other. The valuation goes into capital but not into the daily limit.",
    added: (n: number) => `Already added: ${n}. No need to enter it a second time.`,
    addGoalMore: "Add another goal",
    goalsTitle: "Goals",
    goalsText:
      "Optional: what you are saving for. The amount and date, we will calculate the rest.",
    resultTitle: "Your first number",
    perDay: "can be spent per day",
    perDayUntil: (d: string, days: number) => `until ${d}, ${days} d`,
    reserve: "Reserve",
    reserveText: (m: string) => `Free money on accounts: ${m}`,
    reserveDays: (n: number) => `Lasts for about ${n} d of mandatory expenses`,
    missingTitle: "Not enough data yet",
    missingText:
      "The number appears when there is an account with a balance and at least one confirmed income payout or payment. You can go through these steps now or later.",
    missingAccounts: "No account with a known balance",
    missingIncome: "No confirmed income (then we count 30 days)",
    goTo: "Go to the step",
    preliminary: "The number is recalculated when you update balances, income and payments.",
    finish: "Open my Baiyz",
    summary: "What is filled in",
    filled: (n: number) => `filled in: ${n}`,
    empty: "empty for now",
  },
};
