import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Activity, Camera, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import type { ProfilePatch, User } from "@/api/types";
import { updateSession } from "@/lib/auth";
import { ru } from "@/i18n/ru";
import { money } from "../model";
import { Panel } from "../shared";
import { Missing } from "./common";
import { FormError } from "./forms";
import { CityPicker } from "../CityPicker";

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
const AVATAR_SIDE = 192;
const opt = (v: FormDataEntryValue | null) =>
  v === null || String(v).trim() === "" ? null : Number(v);

/** A picked image becomes a small square JPEG data URL, so the profile never carries a large file. */
export function shrinkImage(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    if (!/^image\/(png|jpeg|webp)$/.test(file.type)) return reject(new Error(p.avatarBad));
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const side = Math.min(img.width, img.height);
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = AVATAR_SIDE;
      const ctx = canvas.getContext("2d");
      if (!ctx) return reject(new Error(p.avatarFail));
      ctx.drawImage(
        img,
        (img.width - side) / 2,
        (img.height - side) / 2,
        side,
        side,
        0,
        0,
        AVATAR_SIDE,
        AVATAR_SIDE,
      );
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(p.avatarFail));
    };
    img.src = url;
  });
}

export function Avatar({ me, size = 72 }: { me: Pick<User, "name" | "avatar">; size?: number }) {
  return me.avatar ? (
    <img
      className="nav-avatar"
      src={me.avatar}
      alt=""
      width={size}
      height={size}
      style={{ width: size, height: size }}
    />
  ) : (
    <span className="nav-avatar nav-avatar-initials" style={{ width: size, height: size }} aria-hidden="true">
      {(me.name.trim()[0] ?? "?").toUpperCase()}
    </span>
  );
}

/** Who the person is: photo, name, contacts, language, city and time zone; the hours they work for the price of an hour. */
export function GeneralSection({
  me,
  notify,
}: {
  me: User;
  notify: (m: string) => void;
}) {
  const qc = useQueryClient();
  const file = useRef<HTMLInputElement>(null);
  const [city, setCity] = useState(me.city);
  const [pictureError, setPictureError] = useState("");
  const save = useMutation({
    mutationFn: (patch: ProfilePatch) => api.updateMe(patch),
    onSuccess: (u) => {
      qc.setQueryData(["me"], u);
      updateSession({ user: { name: u.name, city: u.city } });
      notify(t.saved);
    },
  });
  const hourly = me.plannedIncome != null && me.workHours ? me.plannedIncome / me.workHours : null;
  return (
    <>
      <div className="nav-profile-grid">
        <Panel title={p.avatarTitle}>
          <div className="nav-avatar-row">
            <Avatar me={me} />
            <div>
              <div className="nav-actions">
                <button className="nav-secondary" onClick={() => file.current?.click()}>
                  <Camera size={16} /> {p.avatarChange}
                </button>
                {me.avatar && (
                  <button
                    className="nav-secondary"
                    disabled={save.isPending}
                    onClick={() => save.mutate({ avatar: null })}
                  >
                    <Trash2 size={16} /> {p.avatarRemove}
                  </button>
                )}
              </div>
              <p className="nav-small">{p.avatarHint}</p>
            </div>
            <input
              ref={file}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              hidden
              aria-label={p.avatarChange}
              onChange={async (e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (!f) return;
                setPictureError("");
                try {
                  save.mutate({ avatar: await shrinkImage(f) });
                } catch (err) {
                  setPictureError(err instanceof Error ? err.message : p.avatarFail);
                }
              }}
            />
          </div>
          {pictureError && (
            <p className="nav-error" role="alert">
              {pictureError}
            </p>
          )}
        </Panel>
        <Panel title={t.hourTitle}>
          <span className="nav-icon">
            <Activity />
          </span>
          {hourly ? (
            <>
              <p className="nav-large">
                {money(hourly)} <span className="nav-small">/ час</span>
              </p>
              <p className="nav-small">
                Покупка за 10 000 ₸ — примерно {(10000 / hourly).toFixed(1).replace(".", ",")} ч.
                работы.
              </p>
            </>
          ) : (
            <Missing>{t.hourEmpty}</Missing>
          )}
        </Panel>
      </div>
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
              workHours: opt(f.get("hours")),
            });
          }}
        >
          <label className="nav-field">
            {t.name}
            <input name="name" required maxLength={120} defaultValue={me.name} />
          </label>
          <label className="nav-field">
            {p.email}
            <input name="email" type="email" value={me.email} readOnly aria-describedby="email-hint" />
            <span id="email-hint" className="nav-small">
              {p.emailHint}
            </span>
          </label>
          <label className="nav-field">
            {p.phone}
            <input
              name="phone"
              type="tel"
              maxLength={32}
              autoComplete="tel"
              pattern="\+?[0-9 ()\-]{6,24}"
              defaultValue={me.phone ?? ""}
            />
            <span className="nav-small">{p.phoneHint}</span>
          </label>
          <label className="nav-field">
            {p.language}
            <select name="language" defaultValue={me.language ?? "ru"}>
              {LANGS.map((l) => (
                <option key={l} value={l}>
                  {p.languages[l]}
                </option>
              ))}
            </select>
            <span className="nav-small">{p.languageHint}</span>
          </label>
          <div className="nav-field">
            {t.city}
            <CityPicker name="city" value={city} onChange={setCity} />
          </div>
          <label className="nav-field">
            {t.timezone}
            <select name="timezone" defaultValue={me.timezone ?? "Asia/Almaty"}>
              {[...new Set([me.timezone ?? "Asia/Almaty", ...ZONES])].map((z) => (
                <option key={z}>{z}</option>
              ))}
            </select>
          </label>
          <label className="nav-field">
            {t.hours}
            <input
              name="hours"
              type="number"
              min={1}
              max={744}
              step={1}
              placeholder={ru.common.unknown}
              defaultValue={me.workHours ?? ""}
            />
          </label>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <FormError error={save.error} />
        </form>
      </Panel>
    </>
  );
}

