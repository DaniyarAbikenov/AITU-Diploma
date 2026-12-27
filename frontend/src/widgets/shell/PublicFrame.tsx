import { LanguageSwitch } from "@/features/language";
import type { ReactNode } from "react";
import { ru } from "@/shared/i18n/ru";
import "@/shared/styles/navigator.css";

/** Frame of the public pages (landing, sign-in, registration, onboarding) in the Navigator style. */
export function PublicFrame({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="navigator nav-public">
      <header className="nav-public-top">
        <a href="/" className="nav-brand" aria-label={ru.brand.app}>
          <span className="nav-brand-word">{ru.brand.name}</span>
        </a>
        <div className="nav-actions">
          <LanguageSwitch />
          {actions}
        </div>
      </header>
      {children}
    </div>
  );
}
