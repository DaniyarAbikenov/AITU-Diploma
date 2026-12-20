import { ChevronRight } from "lucide-react";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { demoEnabled } from "@/shared/lib/env";
import { ALL_OPEN, useFeatures } from "@/shared/lib/features";
import { InstallButton } from "@/features/install/InstallPrompt";
import { Avatar } from "@/features/profile/ProfileGeneral";
import { LogoutButton, ModeSwitch, type NavMode } from "@/widgets/shell/NavigatorFrame";
import type { Tab } from "@/shared/model/model";

/** «Ещё»: the profile, the sections that are not in the bottom bar, settings and the way out. A page, not a window. */
export function MoreScreen({
  name,
  mode,
  onMode,
  go,
}: {
  name: string;
  mode: NavMode;
  onMode: (m: NavMode) => void;
  go: (t: Tab, extra?: Record<string, string | null>) => void;
}) {
  const session = useSession();
  const role = session?.user.role;
  const mine = useFeatures();
  const features = mode === "live" ? mine : ALL_OPEN;
  const observer = mode === "live" && role === "observer";
  const row = (label: string, open: () => void) => (
    <li key={label}>
      <button type="button" onClick={open}>
        <span>{label}</span>
        <ChevronRight size={18} aria-hidden="true" />
      </button>
    </li>
  );
  const link = (label: string, href: string) => (
    <li key={label}>
      <a href={href}>
        <span>{label}</span>
        <ChevronRight size={18} aria-hidden="true" />
      </a>
    </li>
  );
  const modeName = mode === "live" ? ru.mode.live : ru.mode.demo;
  return (
    <div className="nav-more-screen">
      <button
        type="button"
        className="nav-more-card"
        onClick={() => go("profile", { section: "general" })}
      >
        <Avatar me={{ name }} size={48} />
        <span>
          <strong>{name || ru.tabs.profile}</strong>
          {/* the mode is named by the switch right under the card */}
          <small>{mode === "live" ? session?.user.email : modeName}</small>
        </span>
        <ChevronRight size={18} aria-hidden="true" />
      </button>
      {demoEnabled() && <ModeSwitch mode={mode} onMode={onMode} />}
      {!observer && (
        <ul>
          {features.open("goals") && row(ru.tabs.goals, () => go("goals"))}
          {features.open("quests") && row(ru.tabs.quests, () => go("quests"))}
          {mode === "live" && features.open("savings") && row(ru.tabs.savings, () => go("savings"))}
        </ul>
      )}
      {mode === "live" && (
        <section aria-labelledby="nav-more-settings">
          <h2 id="nav-more-settings">{ru.nav.settings}</h2>
          <ul>
            {(["general", "security", "finance"] as const).map((section) =>
              row(ru.prof.tabs[section], () => go("profile", { section })),
            )}
          </ul>
        </section>
      )}
      <ul>
        {row(ru.tabs.faq, () => go("faq"))}
        {link(ru.nav.privacy, "/privacy")}
        {mode === "live" &&
          (role === "admin" || role === "operator") &&
          link(ru.nav.admin, "/admin")}
      </ul>
      <InstallButton className="nav-secondary" />
      <LogoutButton className="nav-secondary nav-more-logout" />
    </div>
  );
}
