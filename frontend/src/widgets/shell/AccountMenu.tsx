import * as Popover from "@radix-ui/react-popover";
import { Link } from "@tanstack/react-router";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { LogoutButton } from "./NavigatorFrame";

/**
 * The header of the public pages for someone who is signed in: «В приложение» and the same round avatar with the
 * compact menu as in the app. While the session is not known yet it holds the place of both, so nothing jumps.
 * Signed out: renders `signedOut` (the «Войти» button of the page).
 */
export function AccountMenu({ signedOut }: { signedOut?: React.ReactNode }) {
  const session = useSession();
  if (session === undefined) return <span className="pub-account-hold" aria-hidden="true" />;
  if (!session) return <>{signedOut}</>;
  const name = session.user.name ?? "";
  const initial = (name.trim()[0] ?? session.user.email?.[0] ?? "").toUpperCase();
  return (
    <div className="pub-account">
      <Link to="/navigator" className="pub-open">
        <span className="pub-open-long">{ru.landingV3.openApp}</span>
        <span className="pub-open-short">{ru.landingV3.openAppShort}</span>
      </Link>
      <Popover.Root>
        <Popover.Trigger className="nav-avatar-button" aria-label={ru.nav.account}>
          <span aria-hidden="true">{initial || "·"}</span>
          {name && (
            <span className="sr-only" data-testid="nav-account-name">
              {name}
            </span>
          )}
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content className="navigator nav-account-menu" align="end" sideOffset={8}>
            {name && <strong>{name}</strong>}
            <Popover.Close asChild>
              <a className="pub-menu-link" href="/navigator?tab=profile">
                {ru.tabs.profile}
              </a>
            </Popover.Close>
            <Popover.Close asChild>
              <a className="pub-menu-link" href="/navigator?tab=faq">
                {ru.tabs.faq}
              </a>
            </Popover.Close>
            <LogoutButton />
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>
    </div>
  );
}
