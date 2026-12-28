import { LANGS, LANG_NAMES, getLang, type Lang } from "@/shared/i18n/lang";
import { Select } from "@/shared/ui/select";

import { switchLang } from "./switchLang";

/** The language list, each name in its own language: «Русский · Қазақша · English». */
export function LanguageSwitch({ className = "" }: { className?: string }) {
  return (
    <div className={`lang-switch ${className}`}>
      <Select
        aria-label="Язык · Тіл · Language"
        value={getLang()}
        onChange={(e) => void switchLang(e.target.value as Lang)}
      >
        {LANGS.map((l) => (
          <option key={l} value={l} lang={l}>
            {LANG_NAMES[l]}
          </option>
        ))}
      </Select>
    </div>
  );
}
