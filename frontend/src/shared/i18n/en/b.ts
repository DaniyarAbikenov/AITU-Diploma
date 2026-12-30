import type { PartialDict } from "../ru";

export const enB: PartialDict = {
  pub: {
    brandTagline: "YOUR FINANCIAL ROUTE",
    login: "Sign in",
    register: "Create an account",
    demo: "Open the demo",
    landingTitle: "Nine days to payday and 41,000 on the card. Will it last?",
    landingText: "Baiyz answers at once, with one number for today.",
    landingCta: "Start",
    landingShotAlt: "The Baiyz screen: how much you can spend per day and the nearest payments",
    landingStories: [
      "On Saturday you are invited to a restaurant. You open Baiyz and see how much you can spend today. Whether you go is up to you, but you already know what will happen to the rest of the week.",
      "A reminder about the yearly insurance arrives. You add the payment and the number for each day is recalculated. You see in advance how it affects the month, not at the end when it is too late.",
    ],
    landingClose: "Your first number for today will be ready in a couple of minutes.",
    loginTitle: "Welcome back",
    passkeyLogin: "Sign in with Face ID or a fingerprint",
    passkeyOr: "or",
    registerTitle: "Create an account",
    email: "Email",
    password: "Password",
    name: "What should we call you",
    noAccount: "No account?",
    haveAccount: "Already have an account?",
    continue: "Continue",
    emailInvalid: "Check the address: it should look like name@example.com",
    consent:
      "I agree to the processing of my personal data so that the service can work. The data can be exported and deleted in the profile.",
    consentText: "Consent text",
    privacyLink: "Privacy policy",
    consentRequired: "Tick the consent box: an account cannot be created without it",
    passwordNew: (n: number) => `Password, at least ${n} characters`,
    passwordShort: (n: number) => `At least ${n} characters`,
    nameShort: "What should we call you?",
    cityTitle: (name?: string) => (name ? `${name}, where do you live?` : "Where do you live?"),
    cityText: "The city is needed to compare your spending with prices near you.",
  },
  cert: {
    intro: (day: string) =>
      `This is a debt certificate as of ${day}. No operations will come from it: check the balances against the loans in the app.`,
    debt: (sum: string) => `Debt balance ${sum}`,
    noOverdue: "nothing overdue",
    overdue: (sum: string) => `overdue ${sum}`,
    overdueUnknown: "overdue amount not given",
    closed: (day: string | null) =>
      day ? `The contract was closed on ${day}, no debt` : "No debt",
    action: "What to do",
    skip: "Skip",
    update: (name: string) => `Update “${name}”`,
    create: "Add a new loan",
    appUnknown: "The balance is not given in the app.",
    same: "The balance matches what the app calculates.",
    differs: (app: string, bank: string, diff: string, more: boolean) =>
      `In the app ${app}, by the certificate ${bank}: ${diff} ${more ? "more" : "less"}.`,
    older: (day: string) => `The balance in the app is newer than the certificate (from ${day}).`,
    newHint: "The certificate has no payment: pick a term and the app will calculate it itself.",
    name: "Name",
    kind: "Type",
    term: "Term, months",
    termLeft: "In how many months you will repay it",
    termOther: "Other",
    termOwn: "Your own number of months",
    payment: (payment: string, sum: string, n: string) =>
      `Payment ${payment} a month: ${sum} over ${n} mo.`,
    paymentsLeft: (n: number) => `Payments left: about ${n}.`,
    noInterest:
      "Interest is not counted: the exact payment can be set later in “Payments and income”.",
    day: "Payment day",
    dayKnown: "Same as your loans.",
    dayOneOf: "Taken from your loans: their days differ, please check.",
    problem: {
      twice: "One loan is chosen for two contracts.",
      incomplete: "For a new loan enter the name, term and payment day.",
    },
    save: "Save balances",
    keeps: "The file and your personal data from it are not stored.",
    done: (updated: number, created: number, closed = 0) =>
      `Balances saved. Updated: ${updated}, added: ${created}${closed ? `, closed: ${closed}` : ""}.`,
    missingTitle: (n: number) =>
      n === 1
        ? "One loan disappeared from the certificate"
        : `Loans missing from the certificate: ${n}`,
    missingHint:
      "They were in the certificate before, but are not in this one. Maybe you closed them. The app closes nothing by itself: you tell it.",
    missingRow: (name: string, debt: string | null) => (debt ? `${name}, balance ${debt}` : name),
    missingClosed: "Closed",
    missingOpen: "No, still paying",
    missingNote: "A closed loan leaves the payment plan and the load calculation from this month.",
    onLoan: (day: string) => `By the certificate of ${day}`,
  },
  loanAsk: {
    title: (n: number) =>
      n === 1 ? "Which loan is this payment for?" : `Which loans are these payments for? (${n})`,
    hint: "The name and amount fit several instalment plans. Until you choose, the balances do not change.",
    pick: "Choose a loan",
    option: (name: string, payment: string, left: string | null) =>
      `${name}, payment ${payment}${left ? `, balance ${left}` : ""}`,
  },
  prices: {
    title: "Prices in your city",
    intro:
      "Official prices of the statistics bureau and prices people report. Your own price is visible only to you; the common figure appears when several people have reported one.",
    city: "City",
    item: "Product",
    pick: "Choose a product",
    price: "Price, ₸",
    priceFor: (unit: string) => `Price, ₸ per ${unit}`,
    noStore: "No store needed: the price you saw in the city is enough.",
    save: "Save the price",
    official: "By statistics",
    people: "From people",
    mine: "My price",
    remove: "Remove",
    count: (n: number) => `(${n} people)`,
    few: (_n: number, _min: number) => "not enough data",
    byStat: (p: string) => `by statistics ${p}`,
    noOfficial: (city: string) =>
      `There are no official prices for “${city}” yet: only prices from people will be here.`,
  },
  dream: {
    title: "Dreams",
    add: "Goal with stages",
    empty:
      "A goal with stages joins several goals: for example, a cushion, small debts, the main debt.",
    name: "What do you want to save for",
    namePlaceholder: "For example: a trip, a safety cushion, paying off a loan",
    why: "What it gives you (optional)",
    whyPlaceholder: "For example: peace of mind, more freedom in the budget",
    whyHint:
      "Visible only to you. It does not go into the bank report, to observers or into hints.",
    saved: "Goal with stages saved",
    noStages: "No stages yet: add goals as stages.",
    overall: (when: string) => `All stages at the current pace: ${when}`,
    reached: "All stages are done",
    done: "done",
    of: "of",
    noDate: "the date is not defined yet: there are no contributions",
    since: (a: string) => `not before ${a}`,
    between: (a: string, b: string) => `${a} — ${b}`,
    rangeNote: "Dates: from the current pace to a pace 30 % lower.",
    addStage: "Add a goal as a stage",
    removeStage: "Remove from the stages",
    noFreeGoals: "All goals are already stages. You can add a new goal above.",
    deleteConfirm: (name: string) =>
      `Delete “${name}”? The stage goals will remain as separate goals.`,
  },
};
