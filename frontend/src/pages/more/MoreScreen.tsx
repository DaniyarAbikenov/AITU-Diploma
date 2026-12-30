import { ChevronRight } from "lucide-react";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { useFeatures } from "@/shared/lib/features";
import { InstallButton } from "@/features/install";
import { Avatar } from "@/features/profile";
import { LogoutButton } from "@/widgets/shell";
import type { Tab } from "@/shared/model/model";

/** «Ещё»: the profile, the sections that are not in the bottom bar, settings and the way out. A page, not a window. */
export function MoreScreen({
  name,
  go,
}: {
  name: string;
  go: (t: Tab, extra?: Record<string, string | null>) => void;
}) {
  const session = useSession();
  const role = session?.user.role;
  const features = useFeatures();
  const observer = role === "observer";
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
          <small>{session?.user.email}</small>
        </span>
        <ChevronRight size={18} aria-hidden="true" />
      </button>
      {!observer && (
        <ul>
          {features.open("goals") && row(ru.tabs.goals, () => go("goals"))}
          {features.open("quests") && row(ru.tabs.quests, () => go("quests"))}
          {features.open("savings") && row(ru.tabs.savings, () => go("savings"))}
        </ul>
      )}
      <section aria-labelledby="nav-more-settings">
        <h2 id="nav-more-settings">{ru.nav.settings}</h2>
        <ul>
          {(["general", "security", "finance"] as const).map((section) =>
            row(ru.prof.tabs[section], () => go("profile", { section })),
          )}
        </ul>
      </section>
      <ul>
        {row(ru.tabs.faq, () => go("faq"))}
        {link(ru.nav.privacy, "/privacy")}
        {(role === "admin" || role === "operator") && link(ru.nav.admin, "/admin")}
      </ul>
      <InstallButton className="nav-secondary" />
      <LogoutButton className="nav-secondary nav-more-logout" />
    </div>
  );
}
