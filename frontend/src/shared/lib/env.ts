/**
 * VITE_APP_ENV=production turns off everything that is made of demo data: the "Демо" mode and its switch, the links to
 * it, the synthetic statement and the mock API. The server has the same switch (APP_ENV=production) and refuses the
 * demo account, the dev user and the synthetic import on its own.
 * Functions, not constants: the value is read when it is used, so a test can switch it.
 */
export const isProduction = () =>
  (import.meta.env.VITE_APP_ENV as string | undefined) === "production";
/** Demo mode and demo data are for development and trials only. */
export const demoEnabled = () => !isProduction();
/** Where the backend answers. */
export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api/v1";
/** The Telegram bot's username without @ (its link on the landing); VITE_TELEGRAM_BOT replaces it at the build. */
export const telegramBot = () =>
  ((import.meta.env.VITE_TELEGRAM_BOT as string | undefined) ?? "baiyzapp").replace(/^@/, "");
