import { ADDRESS, EMAIL, OPERATOR_EN, RETENTION_DAYS, type LegalDoc } from "./legal-facts";

const DATE = "8 December 2026";
const POLICY_DATE = "30 December 2026";
const RETENTION = `${RETENTION_DAYS} days`;

export const privacyPolicyEn: LegalDoc = {
  title: "Privacy Policy",
  updated: POLICY_DATE,
  sections: [
    {
      heading: "1. Who processes the data",
      body: [
        `The operator of the Baiyz service: ${OPERATOR_EN}, Astana. Requests about personal data: ${EMAIL}.`,
        "The service helps plan personal finances. It does not make payments, does not connect to banks and does not give investment or legal advice.",
      ],
    },
    {
      heading: "2. What data is processed",
      body: [
        [
          "account data: name, email, password (stored only as a hash);",
          "profile data, if you give it: phone, photo, city, time zone, the cost of an hour of your work;",
          "data from bank statements (Kaspi, Halyk, Freedom, Forte, Eurasian Bank): dates, amounts, currencies, operation descriptions, names of payees and payers, balances;",
          "what you enter by hand: accounts, income, mandatory payments, debts, goals, property, categories and rules;",
          "the label of the link that brought you (for example, instagram), if it had one;",
          "technical data: details of sign-in sessions and the device, the IP address to protect against password guessing;",
          "an action log: which action (sign-in, import, change or deletion of a record) and when it was done, without amounts and operation texts. The log is kept after the data in the profile is deleted.",
        ],
        "Operation descriptions in statements may contain names and other details of third parties. Upload only your own statements.",
        "The statement file is used for parsing and is not stored in the database: the details recognised from it are stored. Exception: a statement sent to the Telegram bot is stored in the database until you answer, cancel or the waiting time runs out, and is then deleted.",
      ],
    },
    {
      heading: "3. Why the data is processed",
      body: [
        [
          "registration and sign-in to the account;",
          "parsing statements, calculating the daily limit, plans, forecasts and hints;",
          "protecting the account and keeping the service working;",
          "usage statistics: which step users reach, which sections they open and where errors occur.",
        ],
        "The data is not sold and is not used for advertising.",
      ],
    },
    {
      heading: "4. Where the data is stored and who can access it",
      body: [
        "The data is stored in a PostgreSQL database on the server of the hosting provider hoster.kz, located in the Republic of Kazakhstan.",
        [
          "the hosting provider hoster.kz receives the data to the extent needed for the server to work;",
          "the error collection service Sentry (USA) receives technical details of errors: the type of error, the place in the code, the address of the request or page without record numbers and without the numeric user identifier. Amounts, operation descriptions, email, tokens and the user's IP address are not sent there;",
          "observers to whom you yourself have opened access see what you shared;",
          "service administrators see account details: email, name, time of last activity, the list of your accounts (bank, name, type, currency, last digits of the number, number of operations), statement import results and the action log;",
          "to help you and to fix errors, an administrator can sign in to the service on your behalf for a time (up to 30 minutes): they then see and can change your financial data, but cannot change the password, delete the account or export all the data; each such sign-in and all changes are written to the log;",
          "an administrator can set you a new password (the old one cannot be learned) and, at your request, delete your data;",
          "operators and administrators of the service can view your data without the right to change it, each such view is written to the log;",
          "state bodies receive data only in cases provided for by the legislation of the Republic of Kazakhstan.",
        ],
        "Pages of the site load a font from Google Fonts servers, so Google receives technical details of the request (for example, the IP address).",
        "Cross-border transfer: outside the Republic of Kazakhstan, technical details of errors are passed to Sentry (USA), details of the font request are received by Google, and usage statistics are passed to Google Analytics (USA). The basis for the transfer: your consent.",
      ],
    },
    {
      heading: "5. Usage statistics (Google Analytics)",
      body: [
        "To understand what in the service is unclear or does not work, Google Analytics 4, a third-party service of Google, is used. It is turned on only for signed-in users who gave consent. It is off in the administration panel.",
        "What is passed:",
        [
          "names of the screens and setup steps opened and the time spent on them;",
          "events: registration, end of setup, passing or skipping the overview tour, the result of a statement upload (the chosen bank, success or error, duration);",
          "a random identifier of the browser from a cookie (up to 60 days);",
          "technical details that Google receives with any request: device type, browser, operating system, language, screen size and approximate location determined by the IP address. Google Analytics 4 does not store the IP address.",
        ],
        "What is not passed: name, email, the user's number in the service, amounts, balances, account names, operation descriptions, the content of statements and real page addresses. Google's advertising features and signals are off.",
        "Retention of event data in Google Analytics: 2 months. Summary reports not tied to a browser may be kept longer.",
        "You can decline at any time: in the profile, in the “Data and privacy” section, clear the “Send usage statistics” mark. The refusal applies in the browser where it is made and does not prevent you from using the service.",
      ],
    },
    {
      heading: "5-1. Numbers to improve the forecast (optional)",
      body: [
        "This is a separate consent, and it is off until you give it. The app works the same with and without it. Consent is given in the profile, in the “Data and privacy” section, or after you upload the first statement; before that you see the row built from your own data.",
        "What is passed: one row for each full month: the month, an income range, the share of spending in income, shares of the built-in spending categories rounded to 5 %, how far the 30, 60 and 90-day forecast missed, the number of banks and the length of history. The purpose: to check and improve forecast intervals on the data of real people, not only on synthetic data.",
        "What is not passed: the statement file and operations, exact amounts and dates, payees and payment descriptions, full name, ID number, card and account numbers, name, email, city, your number in the service.",
        "The rows are tied to you only by a random key stored in your record so that they can be deleted. So this is not anonymous data but de-identified data with a key, and it is treated as personal. The data stays in the same database in the territory of the Republic of Kazakhstan and is not transferred abroad.",
        "Rows enter the shared calculation only when they have been collected from at least 20 different people.",
        "Consent can be withdrawn with one button in the profile: the sharing is turned off, the rows already shared are deleted at once, shared corrections are recalculated without them. Everything shared can be seen and downloaded there too. Deleting the account or the data deletes these rows as well.",
        "Category hints (the “Help others with categories” section): off by default. If you turn it on, only the seller's name and the category you chose go to the shared registry, without amounts, dates and any link to you.",
        "The hint “Possibly: …” is built from a list of places from OpenStreetMap kept in our database: data © OpenStreetMap contributors, ODbL licence (openstreetmap.org/copyright). Nothing about you is sent to that list: it is shared and holds no people, amounts or dates.",
      ],
    },
    {
      heading: "6. How long the data is kept and how to delete it",
      body: [
        `Data retention period: ${RETENTION}. The data can be deleted at any time in the profile or on request to ${EMAIL}.`,
        "In the profile, in the “Data and privacy” section, you can export your data, erase it or delete the whole account.",
        "Backups, technical logs and the action log are kept for no more than 3 years and can be deleted sooner at your request.",
      ],
    },
    {
      heading: "7. Your rights",
      body: [
        "You can find out which of your data is processed, correct it, demand its deletion and withdraw consent. To do so use the profile or write to " +
          EMAIL +
          ". Response time: 7 working days.",
      ],
    },
    {
      heading: "8. Protection and changes to the policy",
      body: [
        "Technical protection measures are applied, including password hashing and limits on sign-in attempts. No service can guarantee absolute security.",
        "A new version is published on this page with the date of the change.",
      ],
    },
  ],
};

export const dataConsentEn: LegalDoc = {
  title: "Consent to the processing of personal data",
  updated: DATE,
  sections: [
    {
      heading: "Consent",
      body: [
        `By ticking the consent box at registration, I voluntarily give the operator (${OPERATOR_EN}, Astana) consent to the collection and processing of my personal data in accordance with the legislation of the Republic of Kazakhstan.`,
      ],
    },
    {
      heading: "List of data",
      body: [
        "Name, email, profile data, details from the bank statements I upload (operations, amounts, dates, descriptions, balances), the financial details I enter, technical data about sign-in and de-identified statistics of the use of the service.",
      ],
    },
    {
      heading: "Purposes and actions",
      body: [
        "Purposes: running the account, parsing statements, calculations, forecasts and hints on personal finances, protecting the service, usage statistics.",
        "Actions: collection, recording, systematisation, storage, change, use, de-identification, blocking and deletion.",
        "I also agree to the transfer of data to the hosting provider hoster.kz and its storage on its server in the Republic of Kazakhstan, and to cross-border transfer: technical details of errors to Sentry (USA), details of the font request to Google and usage statistics to Google Analytics (USA; it can be declined in the profile). Observers get the data only if I open access to them myself, state bodies — in cases provided for by law.",
      ],
    },
    {
      heading: "Term and withdrawal",
      body: [
        `The consent is valid until the account is deleted or until it is withdrawn. Data retention period: ${RETENTION}.`,
        `Consent can be withdrawn by deleting the account in the profile or by writing to ${EMAIL}. After withdrawal the service can no longer be used.`,
      ],
    },
  ],
};
