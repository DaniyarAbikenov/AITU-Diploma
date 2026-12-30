import type { PartialDict } from "../ru";

export const enC: PartialDict = {
  imp: {
    title: "Upload a statement",
    text: "PDF statements of Kaspi Gold, Kaspi Deposit, Kaspi Pay (a sole proprietor's account), Halyk, Freedom, ForteBank (card and deposit), Eurasian Bank and Bank CenterCredit deposits for the last 3–6 months, and also the Kaspi debt certificate. You can pick several files at once: the bank and account are found for each file separately; uploading again does not double the operations.",
    drop: "Drop one or more PDFs here or",
    choose: "Choose files",
    addMore: "Add more files",
    files: (n: number) => `Statement files: ${n}`,
    remove: (name: string) => `Remove the file ${name}`,
    queued: "Waiting in the queue…",
    tooMany: (n: number) =>
      `Up to ${n} files can be uploaded at a time: add the rest after the upload.`,
    syntheticName: "Synthetic statement",
    categorizing: "Finding the categories…",
    synthetic: "No statement at hand? Upload a synthetic one",
    syntheticConfirm:
      "Add a made-up statement (synthetic operations) to your account? You will have to delete them by hand later. To try the app it is better to use the demo account.",
    added: (n: number) => `Operations added: ${n}`,
    none: "There are no new operations: all operations of this statement were uploaded earlier.",
    review: (n: number) => `Categories need a check: ${n}`,
    skipped: (n: number) =>
      `Rows not uploaded: ${n}. The other operations were uploaded, the reasons are below.`,
    duplicates: (n: number) => `Already uploaded earlier: ${n}`,
    hinted: (n: number) =>
      `For ${n} of them there is a hint about how other people usually mark them: see “Check the categories”.`,
    period: (a: string, b: string) => `Statement period: ${a} — ${b}`,
    again: "Upload more",
    howTo: "How to download a statement in Kaspi",
    howSteps: [
      "Open Kaspi.kz → “My bank”.",
      "Choose the Kaspi Gold card → “Statement”.",
      "Pick the period (6 months is best) and the PDF format.",
      "Press “Download” and upload the file here.",
    ],
    privacy:
      "The file is read on the server and is not stored after the operations are extracted. We do not sell data or give it to advertisers. The policy says who receives what.",
    nextStep: "Check the accounts in the profile and the list in “Payments and income”.",
    device: {
      modeTitle: "Where to read the statement",
      onDevice: "On this device",
      onDeviceHint: "The file stays with you, only the operations go to the server.",
      onServer: "On the server",
      onServerHint: "The whole file goes to the server and is not kept after it is read.",
      hideNames: "Hide names, ID numbers and card numbers in transfers",
      keepFile: "If the statement cannot be read, keep the file to find the error",
      loading: "Loading the reader, once (about 10 MB)…",
      reading: "Reading the statement on this device…",
      willSend: (n: number) => `${n} operations will go to the server. The file is not sent.`,
      showSent: "Show what will be sent",
      sentNote:
        "This is how the server will see the operations. Sums and dates stay, and they can still point to a person.",
      failed: "The statement could not be read on this device.",
      sendFile: "Send the file to the server",
      sendFileHint: "The whole file goes to the server.",
      certificate: "The server reads the debt certificate.",
      unavailable: "Reading on the device is not available here, the server will read the file.",
    },
    previewTitle: "Check before uploading",
    reading2: "Reading the statement…",
    slow: "A large statement takes up to a minute. Do not close the page.",
    inStatement: (bank: string, name: string, mask: string) =>
      `In the statement: ${bank} · ${name}${mask ? ` · number ${mask}` : ""}`,
    summary: (n: number, from: string, to: string) => `Operations: ${n} · period ${from} — ${to}`,
    opening: (v: string) => `Opening balance in the header: ${v}`,
    closing: (v: string) => `Closing balance in the header: ${v}`,
    target: "This is the account",
    newAccount: "Create a new account",
    byNumber: "Found by the number from the statement.",
    bySaved:
      "You have already chosen an account for this card, the statement will go there. You can change the link in “Uploaded statements”.",
    byName:
      "The account number is not found in the statement — the account was picked by name. Check that it is the right one.",
    noMatch: "There is no similar account — a new one will be created, or choose your own account.",
    confirm: "Upload to the chosen account",
    confirmAll: (n: number) => `Upload all (${n})`,
    sameNew:
      "Another statement of this account is in this upload: both will go to one new account.",
    cancel: "Cancel",
    linkedTo: (name: string) => `Linked to the account: ${name}`,
    topup: {
      title: "This deposit has to be topped up every month",
      savingsKind: "The account was created as savings: its money is not part of “can spend”.",
      newGoal: (name: string) => `Create the goal “${name}” on this deposit`,
      linkGoal: (name: string) => `Link the goal “${name}” to this deposit`,
      goalLinked: "The goal is linked to the deposit",
      payment: (amount: string, day: number) =>
        `We suggest a required payment: a top-up of ${amount} around the ${day}th of every month. Confirm it in “Payments and income” and a reminder will come.`,
      estimated: "The top-ups varied: the amount is approximate, refine it before confirming.",
      openPayments: "Refine and confirm the payment",
      estimatedRow:
        "The amount is approximate: the top-ups in the statement varied. Refine it (pencil) and confirm.",
    },
    moveTitle: "Move operations to another account",
    moveTo: "To the account",
    moveConfirm: (from: string, to: string) =>
      `Move all operations of the account “${from}” to “${to}”? The link with future statements moves too.`,
  },
  debts: {
    dtiTitle: "How much income goes to debts",
    dtiEmpty:
      "There are no months where the statements have both income and loan payments — we do not calculate the share.",
    dtiBreakdown: (m: string, debt: string, income: string) =>
      `${m}: payments ${debt} ÷ income ${income} (by the month's operations)`,
    dtiNoIncome: (m: string) =>
      `In ${m} the statements have no income, so we do not calculate the share. Upload the statement of the account where your salary arrives, or check the type of the operations it comes in.`,
    dtiIncomplete: (m: string, inc: string, exp: string) =>
      `In ${m} the income in the statements (${inc}) is far below the confirmed one (${exp}): part of the income is probably marked as transfers between your own accounts or not uploaded. We do not calculate the share.`,
    dtiCheck: "check the data",
    dtiCheckHint:
      "Payments are larger than the month's income: check that no extra operations got into debts and that all income is uploaded.",
    dtiPayments: (n: number) => `Which payments were included (${n})`,
    notDebt: "This is not a debt payment",
    dtiMonthPick: "Details by month",
    dtiMonthOf: (m: string) => `Debt load for ${m}`,
    dtiIncomeUsed: "Income for the month",
    dtiDebtTotal: "Debt payments",
    dtiPaymentsList: "Payments included",
    dtiNoPayments: "No debt payments found for this month.",
    dtiBasis: "Calculated from the month's operations.",
    dtiNoValue: "no data",
    dtiStatus: { ok: "Comfortable", warn: "Attention", risk: "High load" },
    dtiExtra: (sum: string) =>
      `Early repayments of ${sum} are not counted here: they reduce the debt, not the monthly payment.`,
    debtUnknown:
      "The debt balance on loans is not given. You can enter it in the required payment.",
    loansTitle: "Loans and instalment plans",
    loansEmpty:
      "There are no loans or instalment plans. They are added in “Payments and income” as a required payment of the “Loan” or “Instalment plan” kind.",
    loanPayment: (sum: string, day: number) => `Payment ${sum}, on the ${day}th`,
    loanLeft: "Left",
    loanLeftUnknown: "Balance not given",
    loanLeftEstimated: "interest estimated by the rate",
    loanWindow: "About the loan",
    loanWindowTip: "Calendar, schedule, penalties and what if you repay early",
    loanClosesAt: (m: string) => `Closing by the schedule: ${m}`,
    loanKind: { credit: "Loan", installment: "Instalment plan" },
    loanRate: (r: number) => `${r} % a year`,
    loanRateNone: "Rate not given",
    loanPaidShare: (share: string, of: string) => `Repaid ${share} of ${of}`,
    loanNextTitle: "Nearest payment",
    loanNextIn: (days: number) =>
      days === 0 ? "today" : days === 1 ? "tomorrow" : `in ${days} days`,
    loanNextOverdue: "the date has passed, the payment is not found in the operations",
    loanNextNone: "The loan is repaid or no payment is set",
    loanScheduleTitle: "Repayment schedule",
    loanScheduleNote:
      "An approximate schedule from the balance, payment and rate. The bank may calculate differently: check with the contract.",
    loanScheduleNone:
      "There is no schedule: enter the debt balance, and with a rate make sure the payment covers the interest.",
    loanScheduleInterest: (sum: string) => `Interest until the end of the term: about ${sum}`,
    loanScheduleChart: "Schedule: how much of each payment goes to the debt and to interest",
    loanPrincipalPart: "To the debt",
    loanInterestPart: "Interest",
    loanLeftSeries: "Balance",
    loanScheduleRows: (n: number) => `All payments (${n})`,
    loanCalendarTitle: "Payment calendar",
    loanCalendarDone: "paid",
    loanCalendarMore: (n: number) => `and ${n} more by the schedule`,
    loanCalendarEmpty: "No payments yet",
    loanPenaltyTitle: "Penalties and late fees",
    loanPenaltyNone: "not given",
    loanPenaltyFee: "Fee for a missed payment",
    loanPenaltyRate: "Late fee per day",
    loanPenaltyRateValue: (r: number) => `${r} % of the payment`,
    loanPenaltyExample: (sum: string) => `Being 10 days late will cost about ${sum}.`,
    loanPenaltyHint:
      "The terms are in the contract. The app does not know them and makes nothing up.",
    loanEdit: "Change the terms",
    loanEditPenalty: "Enter penalties",
    loanWhatIf: "What if you repay early",
    loanWhatIfAmount: "Early repayment amount, ₸",
    loanWhatIfOn: "Repay on",
    loanWhatIfMode: "What to shorten",
    loanWhatIfTerm: "The term (same payment)",
    loanWhatIfPayment: "The payment (same term)",
    loanWhatIfGo: "Calculate",
    loanWhatIfNeedDebt: "To calculate, enter the debt balance.",
    loanWhatIfTerm2: (a: string, b: string) => `Term: ${a} → ${b}`,
    loanWhatIfPay2: (a: string, b: string) => `Payment: ${a} → ${b}`,
    loanWhatIfSaved: (sum: string) => `Interest: saving about ${sum}`,
    loanWhatIfEnds: (a: string, b: string) => `Ends: ${a} → ${b}`,
    loanWhatIfEarlier: (n: string) => `Ends ${n} earlier`,
    loanWhatIfGapNone: (min: string, day: string, until: string) =>
      `The money lasts until ${until}. The lowest balance is ${min}, ${day}.`,
    loanWhatIfGap: (first: string, min: string, day: string) =>
      `The money runs out from ${first}. The lowest balance is ${min}, ${day}.`,
    loanWhatIfGapAnyway: (first: string) =>
      `From ${first} the money runs short even without this payment.`,
    loanWhatIfClosed: "The debt is closed",
    loanWhatIfNever: "the payment does not cover the interest",
    loanMonths: (n: number) => {
      const y = Math.floor(n / 12),
        m = n % 12;
      return [y ? `${y} y.` : "", m || !y ? `${m} mo.` : ""].filter(Boolean).join(" ");
    },
    loanNotFound: "This loan was not found: maybe it was deleted.",
    loanClose: "Close",
    loanShutTitle: "Close by hand",
    loanShutHint:
      "If you have paid this instalment off but the statement does not show it. The debt becomes zero and its payments leave the plan and the forecast.",
    loanShutOn: "Closing date",
    loanShutGo: "Close the instalment",
    loanShutConfirm: "Close the instalment? The debt becomes zero and its payments leave the plan.",
    loanShutDone: (day: string) => `Closed ${day}`,
    loanShutBack: "Reopen",
    loanShutBackConfirm: "Reopen the instalment? You will need to enter the debt again.",
    loansTotal: (sum: string, known: number, total: number) =>
      `${sum} left in total (known for ${known} of ${total})`,
    loansExtraNote:
      "Early repayment reduces the debt balance, but is not part of the income share for debts or the month's spending.",
    unassignedTitle: (n: number) => `Which loan is this payment for? (${n})`,
    unassignedHint:
      "The name fits several loans, and the amount matched no planned payment. Choose the loan once: the choice is remembered, and anything above the planned payment counts as early repayment.",
    unassignedPick: "Choose a loan",
  },
};
