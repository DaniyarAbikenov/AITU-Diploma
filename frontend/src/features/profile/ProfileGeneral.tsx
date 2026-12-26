import { getLang, rememberLang } from "@/shared/i18n/lang";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { ProfilePatch, User } from "@/shared/api/types";
import { updateSession } from "@/shared/lib/auth";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { CityPicker } from "@/features/city";
import { InstallButton } from "@/features/install";
import { useInstallWay } from "@/shared/lib/pwa";
import { NumberInput } from "@/shared/ui/number-input";
import { Select } from "@/shared/ui/select";

const t = ru.live.profile;
const p = ru.prof;
const ZONES = [
  "Asia/Almaty",
  "Asia/Aqtobe",
  "Asia/Aqtau",
  "Asia/Oral",
  "Asia/Qyzylorda",
  "Asia/Atyrau",
];
const LANGS = ["ru", "kk", "en"] as const;

/**
 * A person is shown by the first letter of the name. Uploaded photos are no longer offered; `me.avatar` of those who
 * had one is ignored on purpose (the field stays in the API).
 */
export function Avatar({ me, size = 72 }: { me: Pick<User, "name">; size?: number }) {
  return (
    <span
      className="nav-avatar nav-avatar-initials"
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {(me.name.trim()[0] ?? "?").toUpperCase()}
    </span>
  );
}

/** Who the person is: name, contacts, language, city and time zone. */
export function GeneralSection({ me, notify }: { me: User; notify: (m: string) => void }) {
  const qc = useQueryClient();
  const [city, setCity] = useState(me.city);
  const save = useMutation({
    mutationFn: (patch: ProfilePatch) => api.updateMe(patch),
    onSuccess: (u) => {
      qc.setQueryData(["me"], u);
      qc.invalidateQueries({ queryKey: ["moneyPlan"] });
      updateSession({ user: { name: u.name, city: u.city } });
      notify(t.saved);
      if (u.language && u.language !== getLang()) {
        rememberLang(u.language); // the texts of the screen change with a reload
        window.location.reload();
      }
    },
  });
  return (
    <>
      <Panel title={p.contactTitle}>
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            save.mutate({
              name: String(f.get("name")).trim(),
              phone: String(f.get("phone") ?? "").trim() || null,
              language: String(f.get("language")) as User["language"],
              city: String(f.get("city")).trim(),
              timezone: String(f.get("timezone")),
              dependents: f.get("dependents") ? Number(f.get("dependents")) : null,
            });
          }}
        >
          <label className="nav-field">
            {t.name}
            <input name="name" required maxLength={120} defaultValue={me.name} />
          </label>
          <label className="nav-field">
            {p.email}
            <input name="email" type="email" value={me.email} readOnly />
          </label>
          <label className="nav-field">
            {p.phone}
            <input
              name="phone"
              type="tel"
              maxLength={32}
              autoComplete="tel"
              pattern="\+?[0-9 ()\-]{6,24}"
              placeholder="+7 700 123 45 67"
              defaultValue={me.phone ?? ""}
            />
          </label>
          <label className="nav-field">
            {p.language}
            <Select name="language" defaultValue={me.language ?? "ru"}>
              {LANGS.map((l) => (
                <option key={l} value={l}>
                  {p.languages[l]}
                </option>
              ))}
            </Select>
          </label>
          <div className="nav-field">
            <CityPicker name="city" value={city} onChange={setCity} />
          </div>
          <label className="nav-field">
            {t.timezone}
            <Select name="timezone" defaultValue={me.timezone ?? "Asia/Almaty"}>
              {[...new Set([me.timezone ?? "Asia/Almaty", ...ZONES])].map((z) => (
                <option key={z}>{z}</option>
              ))}
            </Select>
          </label>
          <label className="nav-field">
            {p.dependents}
            <NumberInput name="dependents" min={0} max={20} defaultValue={me.dependents ?? ""} />
            <span className="nav-small">{p.dependentsHint}</span>
          </label>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <FormError error={save.error} />
        </form>
      </Panel>
      <InstallPanel />
    </>
  );
}

/** «Установить приложение»: always here while this browser can install it (not in an installed window). */
function InstallPanel() {
  const way = useInstallWay();
  if (!way) return null;
  return (
    <Panel title={ru.pwa.installTitle}>
      <p className="nav-small">{ru.pwa.installText}</p>
      <div className="nav-actions">
        <InstallButton className="nav-secondary" />
      </div>
    </Panel>
  );
}
