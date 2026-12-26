import { LANGS, LANG_NAMES, getLang } from "@/shared/i18n/lang";

import { switchLang } from "./switchLang";

/** Three buttons «Русский · Қазақша · English», each in its own language. */
export function LanguageSwitch({ className = "" }: { className?: string }) {
  const now = getLang();
  return (
    <div className={`lang-switch ${className}`} role="group" aria-label="Язык · Тіл · Language">
      {LANGS.map((l) => (
        <button
          key={l}
          type="button"
          lang={l}
          className="lang-switch__btn"
          aria-pressed={l === now}
          onClick={() => void switchLang(l)}
        >
          {LANG_NAMES[l]}
        </button>
      ))}
    </div>
  );
}
