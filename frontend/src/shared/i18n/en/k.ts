import type { PartialDict } from "../ru";

export const enK: PartialDict = {
  path: {
    today: "Today",
    todayLine: (xp: number, done: number, all: number) => `Today +${xp} XP · ${done} of ${all}`,
    ofCap: (xp: number, cap: number) => `${xp} of ${cap} XP`,
    done: "Done",
    yesterday: "Yesterday",
  },
  spendCheck: {
    title: "Can I spend",
    placeholder: "Amount, ₸",
    check: "Check",
    yes: "You can",
    no: "Better not",
    error: "Could not check. Try again.",
    limitMoves: (before: string, after: string) =>
      `The daily limit was ${before}, it will be ${after}.`,
    lasts: (until: string) => `The money lasts until ${until}.`,
    maxToday: (max: string) => `Today you can spend up to ${max}.`,
    alreadyShort: (before: string, after: string) =>
      `The money is already ${before} short, with this spending it will be ${after} short.`,
    runsOut: (day: string, short: string) => `The money runs out on ${day}, ${short} short.`,
  },
  reserveCard: {
    step: (sum: string) => `+3 days if you set aside ${sum}`,
    lead: "This is how long you would live on savings if income disappeared and you paid only the essentials.",
    months: (n: number) => `≈ ${n} months without income`,
    underMonth: "less than a month without income",
    scale: (value: string, max: number) => `Reserve: ${value} on a scale from 0 to ${max} days`,
    monthMark: "month",
    targetMark: "goal",
    savings: "Savings",
    earmarked: "Set aside for payments",
    onGoals: "On goals (not in the reserve)",
    essential: "Essential expenses per month",
    how: "How it works",
    notRunOut: "This is not «when all the money runs out».",
    formula: (savings: string, essential: string, days: string) =>
      `${savings} ÷ ${essential} × 30 = ${days}, days are rounded down.`,
    notIncluded: "Not included: card and cash, frozen deposits, money on goals, property.",
  },
  site: {
    maintenance: "Maintenance in progress",
    maintenanceOn: "Maintenance mode is on: only administrators see the site.",
    sectionClosed: "This section is closed for now",
    importsClosed: "Statement uploads are closed for now. You can add operations manually.",
    registrationClosed: "Registration is closed",
  },
  faq: {
    intro: "Short answers to common questions: what the numbers mean and how the sections work.",
    groups: [
      {
        title: "Main screen and spending limit",
        items: [
          {
            q: "What does «You can spend no more than» mean?",
            a: "It is a ceiling, not a target: you do not have to spend the whole amount. The rest can go to goals or the reserve.",
          },
          {
            q: "Until which day is the limit calculated?",
            a: "Until the day before the nearest confirmed income payout. If there are no confirmed payouts ahead, we count 30 days, or 14 if income is irregular.",
          },
          {
            q: "Where does the «We suggest setting aside» amount come from?",
            a: "From free money. This is what stays free on the hardest of the coming days: after your needs and confirmed payments, with income at its lower bound.",
          },
          {
            q: "In what order is money distributed, and does the app transfer anything by itself?",
            a: "First the reserve, then goals by nearest deadline. Nothing is transferred automatically: you make the transfer yourself, in the bank.",
          },
          {
            q: "What are daily needs?",
            a: "Food, travel, communication — an amount per day or per month. If a need is already in the payments list, enter it there: it will not be subtracted twice.",
          },
          {
            q: "How do the rules for each salary work?",
            a: "Rules apply in order. You set the percents and amounts; the app only suggests a split and you confirm it.",
          },
        ],
      },
      {
        title: "Payments, income and linking operations",
        items: [
          {
            q: "Why confirm regular events?",
            a: "They were found in your statements. Only confirmed ones go into the «free per day» calculation; rejected ones are excluded from the forecast.",
          },
          {
            q: "How is money on a deposit different from free money?",
            a: "Capital includes frozen money: it is yours, but it is not in «free per day» and the reserve until the unlock date. After that date the amount enters available money, and it is not income.",
          },
          {
            q: "How do I record a transfer between my own accounts?",
            a: "These are two linked operations, neither income nor expense. Capital does not change.",
          },
          {
            q: "What if the payout is already in the statement?",
            a: "When linking the receipt, choose it from the operations: then the income is not counted twice.",
          },
        ],
      },
      {
        title: "Goals",
        items: [
          {
            q: "How do I put money into a goal?",
            a: "Press «Contribute» on the goal. Or add a «Transfer between own accounts» operation and choose the goal in the «To goal» field.",
          },
        ],
      },
      {
        title: "My path and companion",
        items: [
          {
            q: "What is «My path» and where does XP come from?",
            a: "Five stations: accounts, first plan, weekly check, reserve and month summary. A station is passed when your data shows it: an account is confirmed, income and a payment are added, balances are reconciled, money covers a month of essential expenses, last month's categories are checked. XP for each station is awarded once and is not taken away, even if data changes later. A new level comes every 50 XP. There are no streaks and no penalties.",
          },
          {
            q: "What is needed for each station?",
            a: "Accounts: a confirmed account with a known balance. First plan: confirmed income and at least one mandatory payment. Weekly check: on each account the balance is updated after the first entry, no older than 7 days. Reserve: money on accounts covers a month of essential expenses. Month summary: last month has operations on at least 10 days and no unchecked categories.",
          },
          {
            q: "How do I hide the companion?",
            a: "In «My path», the «Companion» block: turn off «Show the companion». The level, XP and stations stay, and you learn about new stations from a short message. Animations can be turned off there too; if reduced motion is on in the system, the companion stands still.",
          },
          {
            q: "Why is the companion not cheerful when money is short?",
            a: "If before payday there is not enough for payments, the companion stays calm and supportive, without festive reactions. It does not suggest a money decision: the calculation on screen does not depend on the companion.",
          },
        ],
      },
      {
        title: "Forecast, debts and rates",
        items: [
          {
            q: "How do I read the forecast chart?",
            a: "Tap a day on the chart to see its operations and payments.",
          },
          {
            q: "What are «what if» scenarios?",
            a: "It is not a prediction: a shock is applied to your income and expenses, the 90-day forecast is recalculated and compared with the base one.",
          },
          {
            q: "How is debt load (DTI) assessed?",
            a: "Up to 30% — comfortable, 30–50% — pay attention, from 50% banks usually refuse new loans. It is calculated from statements: loan payments ÷ the month's income. Months without income are empty on the chart, not 0 %.",
          },
          {
            q: "What makes up your inflation?",
            a: "Each row is a category: its share in your spending, how much its prices rose over the year and how much this adds to your number.",
          },
          {
            q: "How often are the rates updated?",
            a: "The official rate is published by the National Bank once a day; the server re-reads it every hour, the page every 10 minutes. It is not an intraday exchange rate.",
          },
        ],
      },
      {
        title: "Accounts, categories and settings",
        items: [
          {
            q: "Where does the account balance come from?",
            a: "It is the amount on the date from the statement header or entered by you, not a sum of operations.",
          },
          {
            q: "What does an empty field in the plan parameters mean?",
            a: "An empty field means «not specified», it is not zero.",
          },
          {
            q: "What happens if I hide a category?",
            a: "You can add your own categories, rename any and hide the extra ones. Operations and history are not lost: a hidden category is simply not offered when choosing.",
          },
          {
            q: "Why am I asked to check an operation's category?",
            a: "We are not sure about the category of these operations. Choose the right one; you can apply it to all of the payee's operations at once, then a rule appears.",
          },
          {
            q: "How do I record deposits?",
            a: "Transfer to a deposit: «Add an operation» → type «Transfer between own accounts» → source account and deposit. Capital does not change, it is not an expense. Interest: «Add an operation» on the deposit account → type «Income · interest». Return: in the profile the deposit shows a «Frozen until» date, on that date an unlock event appears in «Dates», after it the money is available. If the money is moved to a current account, that is again a transfer between own accounts.",
          },
          {
            q: "How is property counted?",
            a: "An apartment, a car and other property are part of capital but not of «can spend»: such money is not available at once.",
          },
          {
            q: "How do I save the report for a bank as a PDF?",
            a: "Choose what to include: individual operations do not go into the report. The file is saved through print: choose «Save as PDF».",
          },
          {
            q: "How does a transfer to a goal work?",
            a: "A transfer between your accounts will be recorded. Move the money itself in the bank: the app does not move it.",
          },
          {
            q: "In which currency is the calculation made?",
            a: "The main currency of calculation is tenge (₸). Accounts in dollars, euros and rubles are converted at the official rate.",
          },
          {
            q: "What are hint thresholds?",
            a: "These are your settings, not norms. An empty field restores the default.",
          },
        ],
      },
    ],
  },
};
