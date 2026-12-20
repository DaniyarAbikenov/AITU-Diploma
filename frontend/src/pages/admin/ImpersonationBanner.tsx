import { rolesRu } from "@/shared/i18n/ru-admin";
import { signOut, useSession } from "@/shared/lib/auth";
import "./admin.css";

/** Shown on every page while an administrator works in a user's account. */
export function ImpersonationBanner() {
  const session = useSession();
  if (!session?.back) return null;
  return (
    <div className="adm-banner" role="alert">
      <span>{rolesRu.admin.banner(session.user.name, session.user.email)}</span>
      <button type="button" onClick={() => void signOut()}>
        {rolesRu.admin.bannerExit}
      </button>
    </div>
  );
}
