import { RefreshCw } from "lucide-react";
import { ru } from "@/i18n/ru";
import { applyUpdate, postponeUpdate, useUpdateWaiting } from "@/lib/pwa";
import "./navigator/navigator.css";

const t = ru.pwa;

/** «Доступна новая версия»: the new version starts only when the person presses «Обновить». */
export function UpdateBanner() {
  const waiting = useUpdateWaiting();
  if (!waiting) return null;
  return (
    <div className="nav-notice" role="status">
      <RefreshCw size={16} aria-hidden="true" />
      <span>{t.updateReady}</span>
      <div>
        <button className="nav-notice-yes" onClick={applyUpdate}>
          {t.update}
        </button>
        <button onClick={postponeUpdate}>{t.later}</button>
      </div>
    </div>
  );
}
