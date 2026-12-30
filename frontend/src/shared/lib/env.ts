/**
 * VITE_APP_ENV=production turns off everything that is made of test data: the synthetic statement
 * and the mock API. The server has the same switch (APP_ENV=production) and refuses the demo account, the dev user and
 * the synthetic import on its own.
 * Functions, not constants: the value is read when it is used, so a test can switch it.
 */
export const isProduction = () =>
  (import.meta.env.VITE_APP_ENV as string | undefined) === "production";
/** The synthetic statement is for development and trials only. */
export const syntheticEnabled = () => !isProduction();
/** Where the backend answers. */
export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api/v1";
