import type { PartialDict } from "../ru";

export const enK: PartialDict = {
  path: {
    today: "Today",
    todayLine: (xp: number, done: number, all: number) => `Today +${xp} XP · ${done} of ${all}`,
    ofCap: (xp: number, cap: number) => `${xp} of ${cap} XP`,
    done: "Done",
    yesterday: "Yesterday",
  },
  landingStory: {
    heroNote: "Free. Statements from popular Kazakhstani banks are read automatically.",
    howKicker: "How it works",
    howTitle: "Three steps from a statement to an answer",
    howSub: "You type nothing by hand: Baiyz works from your bank statement.",
    s1Title: "Upload the statement in the app",
    s1Badge: "Best way",
    s1Lead: "Baiyz installs on your phone straight from the site, no App Store or Google Play.",
    s1Steps: [
      "Add Baiyz to your home screen. iPhone: Safari → Share → Add to Home Screen. Android: Chrome → Install app.",
      "Open the statement in your bank's app and save it as a PDF.",
      "Send it to Baiyz. Android: Share → Baiyz. iPhone: save the PDF to Files and tap “Upload a statement” in Baiyz.",
    ],
    s1Telegram:
      "Don't want to install the app? Send the PDF to the Baiyz bot in Telegram. The chat is linked to your account once, in the profile.",
    s1TelegramLink: "Open in Telegram",
    phoneAria: "Example of the Overview screen after a statement is uploaded",
    phoneTitle: "Overview",
    phoneLoaded: "Statement uploaded",
    phoneToday: "You can spend",
    phonePerDay: "a day until payday",
    phoneCard: "On the card",
    phonePayments: "Payments",
    s2Title: "Baiyz finds the essentials",
    s2Text: "Your balance, regular payments and payday. If something is off, it is easy to fix.",
    s2Chips: ["On the card 41,000 ₸", "Payments 18,800 ₸", "9 days to payday"],
    s3Title: "And splits what is free across the days",
    s3Text:
      "What is left after payments is divided by the days until payday. Every number can be opened and checked.",
    s3Formula: "22,200 ₸ ÷ 9 days = 2,466 ₸",
    casesKicker: "Common situations",
    casesTitle: "Life off plan? The number adjusts",
    casesSub: "On the same figures: 41,000 ₸ on the card and 9 days to payday.",
    casesPrev: "Previous situation",
    casesNext: "Next situation",
    casesList: "Situations",
    howTo: "How to do it",
    result: "What you get",
    cases: [
      {
        tab: "Restaurant on Saturday",
        title: "You are invited to a restaurant on Saturday. Can you spend 5,000 ₸?",
        steps: [
          "Open Overview in Baiyz.",
          "In “Can I spend” type the amount and tap “Check”.",
          "Baiyz answers “Yes” or “Better not” and shows what the daily number becomes. Nothing is saved.",
        ],
        big: "about 1,910 ₸",
        note: "a day instead of 2,466 ₸ if you leave 5,000 ₸ at the restaurant",
      },
      {
        tab: "Insurance is due",
        title: "An insurance payment of 9,000 ₸ is coming. What happens to the number?",
        steps: [
          "Open “Payments and income”.",
          "Tap “Add a payment”: name, amount, date.",
          "Baiyz recalculates the daily number with that payment.",
        ],
        big: "about 1,470 ₸",
        note: "a day instead of 2,466 ₸ until the payment is paid",
      },
      {
        tab: "Payday is late",
        title: "Your salary is three days late. How do you count?",
        steps: [
          "If a payout has not arrived on time, Overview asks about it.",
          "Tap “Delayed” and give the new date.",
          "Baiyz recalculates the number up to that date.",
        ],
        big: "about 1,850 ₸",
        note: "a day for 12 days instead of 2,466 ₸ for 9",
      },
    ],
    insideTitle: "Today’s number is only the start",
    insideSub: "From the same statement Baiyz builds the whole picture of the month.",
    example: "Example",
    examples: [
      {
        label: "Example",
        lead: "You can spend",
        big: "2,466 ₸ a day",
        note: "41,000 ₸ − 18,800 ₸ of payments, divided by 9 days",
      },
      {
        label: "Example · month",
        rows: [
          ["Salary", "+550,000 ₸"],
          ["Rent, utilities, phone", "−182,900 ₸"],
          ["Free", "367,100 ₸"],
        ],
      },
      {
        label: "Example",
        lead: "If you spend 4,000 ₸ a day",
        note: "The money lasts 5 days out of 9. You are 13,800 ₸ short before payday.",
      },
      {
        label: "Example · month",
        rows: [
          ["Groceries", "62,400 ₸", 100],
          ["Cafés and restaurants", "28,900 ₸", 46],
          ["Transport", "14,200 ₸", 23],
          ["Subscriptions", "6,500 ₸", 10],
        ],
      },
      {
        label: "Example",
        lead: "Vacation: 120,000 ₸ of 300,000 ₸",
        bar: 40,
        note: "You set aside 30,000 ₸ a month: you will have it in 6 months.",
      },
    ],
  },
  spendCheck: {
    title: "Can I spend",
    placeholder: "Amount, ₸",
    check: "Check",
    yes: "You can",
    no: "Better not",
    error: "Could not check. Try again.",
    limitMoves: (before: string, after: string) =>
      `The daily amount was ${before}, it will be ${after}.`,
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
        title: "Main screen and daily amount",
        items: [
          {
            q: "What does “You can spend a day” mean?",
            a: "It is a ceiling: you do not have to spend the whole amount. The rest can go to goals or the reserve.",
          },
          {
            q: "How do I split my salary?",
            a: "When your salary arrives, a card with the «Split» button appears on the overview. Free money is what you have on accounts minus payments and everyday spending until the next salary and the reserve. Your own items are taken off the limit at once.",
          },
          {
            q: "In what order is money distributed, and does the app transfer anything by itself?",
            a: "In the «Split the salary» window the app suggests sums and you change them as you like. Nothing is transferred automatically: you make the transfer yourself, in the bank.",
          },
          {
            q: "What is everyday spending?",
            a: "Food, travel, communication: an amount per day or per month. If such spending is already in the payments list, leave it there so that it is not counted twice.",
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
            q: "How is money on a deposit different from free money?",
            a: "Capital includes frozen money: it is yours, but it is not in the daily amount or the reserve until the unlock date. After that date the amount enters available money, and it is not income.",
          },
          {
            q: "How do I record a transfer between my own accounts?",
            a: "These are two linked operations, neither income nor expense. Capital does not change.",
          },
          {
            q: "What if the income is already in the statement?",
            a: "Link the income to the operation from the statement: then it is not counted twice.",
          },
        ],
      },
      {
        title: "Goals",
        items: [
          {
            q: "How do I set money aside for a goal?",
            a: "Press “Set aside” on the goal. Or add a “Transfer between own accounts” operation and choose the goal in the “To goal” field.",
          },
        ],
      },
      {
        title: "My path and companion",
        items: [
          {
            q: "What is “My path” and where does XP come from?",
            a: "Five stations: accounts, first plan, weekly check, reserve and month summary. A station is passed when your data shows it: an account is confirmed, income and a payment are added, balances are reconciled, money covers a month of essential expenses, last month's categories are checked. XP for each station is awarded once and is not taken away, even if data changes later. A new level comes every 50 XP. There are no streaks and no penalties.",
          },
          {
            q: "What is needed for each station?",
            a: "Accounts: a confirmed account with a known balance. First plan: confirmed income and at least one mandatory payment. Weekly check: on each account the balance is updated after the first entry, no older than 7 days. Reserve: money on accounts covers a month of essential expenses. Month summary: last month has operations on at least 10 days and no unchecked categories.",
          },
          {
            q: "How do I hide the companion?",
            a: "In “My path”, the “Companion” block: turn off “Show the companion”. The level, XP and stations stay, and you learn about new stations from a short message. Animations can be turned off there too; if reduced motion is on in the system, the companion stands still.",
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
            q: "What are “what if” scenarios?",
            a: "It is not a prediction: a shock is applied to your income and expenses, the 90-day forecast is recalculated and compared with the base one.",
          },
          {
            q: "What is the income share for debts (banks call it DTI)?",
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
            a: "An empty field means “not specified”, it is not zero.",
          },
          {
            q: "What happens if I hide a category?",
            a: "You can add your own categories, rename any and hide the extra ones. Operations and history are not lost: a hidden category is simply not offered when choosing.",
          },
          {
            q: "Why am I asked to check an operation's category?",
            a: "We are not sure about the category of these operations. Choose the right one; you can apply it to all of the payee's operations at once, then a rule appears. Sometimes the category comes with “Possibly: …”: that is a hint from the OpenStreetMap list of places (© OpenStreetMap contributors, ODbL licence); the category changes only when you press Accept.",
          },
          {
            q: "How do I record deposits?",
            a: "Transfer to a deposit: “Add an operation” → type “Transfer between own accounts” → source account and deposit. Capital does not change, it is not an expense. Interest: “Add an operation” on the deposit account → type “Income · interest”. Return: in the profile the deposit shows a “Frozen until” date, on that date an unlock event appears in “Dates”, after it the money is available. If the money is moved to a current account, that is again a transfer between own accounts.",
          },
          {
            q: "How is property counted?",
            a: "An apartment, a car and other property are part of capital but not of “can spend”: such money is not available at once.",
          },
          {
            q: "How do I save the report for a bank as a PDF?",
            a: "Choose what to include: individual operations do not go into the report. The file is saved through print: choose “Save as PDF”.",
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
