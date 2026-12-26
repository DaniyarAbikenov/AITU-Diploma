import { useEffect } from "react";

import { api } from "@/shared/api/client";
import { useSession } from "@/shared/lib/auth";
import { fromTelegram, getLang, hasStoredLang, isLang, rememberLang } from "@/shared/i18n/lang";
import { webApp } from "@/shared/lib/telegram";

/**
 * Keeps the device and the account in step, once per signed-in session:
 * - a device that was never asked takes the language of the account (a new phone, a cleared browser) and reloads;
 * - otherwise the choice made on this device is written to the account, so the bot speaks it too.
 * Inside Telegram a device that was never asked takes the language of the Telegram user.
 */
export function LangSync() {
  const session = useSession();
  const userId = session?.user.id;
  useEffect(() => {
    const code = fromTelegram(webApp()?.initDataUnsafe?.user?.language_code);
    if (!hasStoredLang() && code && code !== getLang() && !userId) {
      rememberLang(code);
      window.location.reload();
      return;
    }
    if (userId == null) return;
    const mine = session?.user.language;
    const here = getLang();
    if (!hasStoredLang() && isLang(mine) && mine !== here) {
      rememberLang(mine);
      window.location.reload();
    } else if (mine !== here) {
      rememberLang(here); // also marks the choice as made
      void api.updateMe({ language: here }).catch(() => undefined);
    }
  }, [userId]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
