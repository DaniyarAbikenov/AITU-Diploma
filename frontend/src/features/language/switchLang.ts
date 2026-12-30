import { api } from "@/shared/api/client";
import { getSession } from "@/shared/lib/auth";
import { getLang, rememberLang, type Lang } from "@/shared/i18n/lang";

/**
 * Switches the language of the interface: remembered on this device (localStorage + cookie), saved in the account
 * when there is one (the bot writes to the person in it), then the page reloads so that every text, including the
 * ones a screen computed earlier, and the hints of the server come in the new language.
 */
export async function switchLang(lang: Lang) {
  if (lang === getLang()) return;
  rememberLang(lang);
  if (getSession()) await api.updateMe({ language: lang }).catch(() => undefined);
  // an address with ?lang= (search results, the bot) would win over the choice just made
  const url = new URL(window.location.href);
  if (url.searchParams.has("lang")) {
    url.searchParams.delete("lang");
    window.history.replaceState(window.history.state, "", url);
  }
  window.location.reload();
}
