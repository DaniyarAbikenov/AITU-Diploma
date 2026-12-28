import { LanguageSwitch } from "@/features/language";
import type { ReactNode } from "react";
import { ru } from "@/shared/i18n/ru";
import "@/shared/styles/navigator.css";
import { AccountMenu } from "./AccountMenu";
import { BrandMark } from "@/shared/ui/BrandMark";

/** Frame of the public pages (landing, sign-in, registration, onboarding) in the Navigator style. */
export function PublicFrame({
  children,
  actions,
  account,
}: {
  children: ReactNode;
  actions?: ReactNode;
  /** Show who is signed in (avatar menu and «В приложение») in the header. */
  account?: boolean;
}) {
  return (
    <div className="navigator nav-public">
      <header className="nav-public-top">
        <a href="/" className="nav-brand" aria-label={ru.brand.app}>
          <BrandMark />
          <span className="nav-brand-word">{ru.brand.name}</span>
        </a>
        <div className="nav-actions">
          <LanguageSwitch />
          {actions}
          {account && <AccountMenu />}
        </div>
      </header>
      {children}
    </div>
  );
}
