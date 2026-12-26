import { api } from "@/shared/api/client";
import { getSession } from "@/shared/lib/auth";
import { LANGS, LANG_NAMES, getLang, rememberLang, type Lang } from "@/shared/i18n/lang";

/**
 * Switches the language of the interface: remembered on this device (localStorage + cookie), saved in the account
 * when there is one (the bot writes to the person in it), then the page reloads so that every text, including the
 * ones a screen computed earlier, and the hints of the server come in the new language.
 */
export async function switchLang(lang: Lang) {
  if (lang === getLang()) return;
  rememberLang(lang);
  if (getSession()) await api.updateMe({ language: lang }).catch(() => undefined);
  window.location.reload();
}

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
