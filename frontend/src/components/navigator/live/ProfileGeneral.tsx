import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Camera, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import type { ProfilePatch, User } from "@/api/types";
import { updateSession } from "@/lib/auth";
import { ru } from "@/i18n/ru";
import { Panel } from "../shared";
import { FormError } from "./forms";
import { CityPicker } from "../CityPicker";
import { InstallButton } from "../InstallPrompt";
import { useInstallWay } from "@/lib/pwa";
import { Select } from "@/components/ui/select";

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
    <span
      className="nav-avatar nav-avatar-initials"
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {(me.name.trim()[0] ?? "?").toUpperCase()}
    </span>
  );
}

/** Who the person is: photo, name, contacts, language, city and time zone. */
export function GeneralSection({ me, notify }: { me: User; notify: (m: string) => void }) {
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
              defaultValue={me.phone ?? ""}
            />
            <span className="nav-small">{p.phoneHint}</span>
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
