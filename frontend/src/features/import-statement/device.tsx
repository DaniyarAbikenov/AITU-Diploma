import { ru } from "@/shared/i18n/ru";
import type { LocalStatement } from "@/shared/lib/local-parse";
import type { ParseSettings } from "./parse-settings";
import { money } from "@/shared/model/model";

const t = ru.imp.device;
export function DeviceSettings({
  settings,
  set,
  canDevice,
}: {
  settings: ParseSettings;
  set: (p: Partial<ParseSettings>) => void;
  canDevice: boolean;
}) {
  return (
    <fieldset className="nav-choices">
      <legend>{t.modeTitle}</legend>
      <label>
        <input
          type="radio"
          name="parse-where"
          checked={settings.where === "device" && canDevice}
          disabled={!canDevice}
          onChange={() => set({ where: "device" })}
        />
        <span>
          {t.onDevice}
          <span className="nav-small">{canDevice ? t.onDeviceHint : t.unavailable}</span>
        </span>
      </label>
      <label>
        <input
          type="radio"
          name="parse-where"
          checked={settings.where === "server" || !canDevice}
          onChange={() => set({ where: "server" })}
        />
        <span>
          {t.onServer}
          <span className="nav-small">{t.onServerHint}</span>
        </span>
      </label>
      <label>
        <input
          type="checkbox"
          checked={settings.hide}
          onChange={(e) => set({ hide: e.target.checked })}
        />
        <span>{t.hideNames}</span>
      </label>
      {(settings.where === "server" || !canDevice) && (
        <label>
          <input
            type="checkbox"
            checked={settings.keep}
            onChange={(e) => set({ keep: e.target.checked })}
          />
          <span>{t.keepFile}</span>
        </label>
      )}
    </fieldset>
  );
}

/** What the server will receive from this file: the number of operations and, on request, the operations themselves. */
export function SentPreview({ local, hide }: { local: LocalStatement; hide: boolean }) {
  return (
    <>
      <p className="nav-small">{t.willSend(local.rows.length)}</p>
      <details className="nav-small">
        <summary>{t.showSent}</summary>
        <p>{t.sentNote}</p>
        <table>
          <tbody>
            {local.rows.slice(0, 12).map((r, i) => (
              <tr key={i}>
                <td>{r.bookedOn}</td>
                <td>{hide ? r.masked : r.merchant}</td>
                <td>{money(r.amountMinor / 100)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}
