import { useState, type ReactNode } from "react";
import { Compass, Database, ChevronDown, Ellipsis, FlaskConical, LogOut } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ru } from "@/i18n/ru";
import { demoEnabled } from "@/lib/env";
import { signOut, useSession } from "@/lib/auth";
import { InstallButton } from "./InstallPrompt";
import { useFocusTarget } from "./url-state";
import {
  MORE_TABS,
  PHONE_SECTIONS,
  PLAN_MAIN,
  PLAN_MORE,
  SECTIONS,
  sectionOf,
  tabs,
  type Tab,
} from "./model";

export type NavMode = "demo" | "live";

/** Segmented switch between the demo and the user's own data (FR-01). */
export function ModeSwitch({ mode, onMode }: { mode: NavMode; onMode: (m: NavMode) => void }) {
  return (
    <div className="nav-mode-switch" role="group" aria-label={ru.mode.switchLabel}>
      {(["live", "demo"] as const).map((m) => (
        <button
          key={m}
          type="button"
          className={mode === m ? "active" : ""}
          aria-pressed={mode === m}
          onClick={() => onMode(m)}
        >
          {m === "live" ? <Database size={15} /> : <FlaskConical size={15} />}
          {m === "live" ? ru.mode.live : ru.mode.demo}
        </button>
      ))}
    </div>
  );
}

/** Ends the session here and on the server: under "Questions and answers" in the sidebar, in "More" on a phone. */
export function LogoutButton({ className = "" }: { className?: string }) {
  const session = useSession();
  const qc = useQueryClient();
  if (!session) return null;
  return (
    <button
      type="button"
      className={className}
      onClick={async () => {
        await signOut();
        qc.clear();
        window.location.href = "/";
      }}
    >
      <LogOut size={18} aria-hidden="true" /> {ru.nav.logout}
    </button>
  );
}

export function Brand({ tagline = ru.brand.tagline }: { tagline?: string }) {
  return (
    <>
      <span className="nav-brand-mark">
        <Compass size={22} />
      </span>
      <span className="nav-brand-text">
        {ru.brand.name}
        <small>{tagline}</small>
      </span>
    </>
  );
}

/** The phone has room for four sections; the rest open from "More". */
function PhoneBar({ tab, go }: { tab: Tab; go: (t: Tab) => void }) {
  const [more, setMore] = useState(false);
  const inMore = MORE_TABS.includes(tab);
  return (
    <nav className="nav-bar" aria-label={ru.nav.phoneLabel}>
      {PHONE_SECTIONS.map(({ key, name, icon: Icon, tab: target }) => {
        const active = sectionOf(tab) === key;
        return (
          <button
            key={key}
            className={active ? "active" : ""}
            aria-current={active ? "page" : undefined}
            onClick={() => go(target)}
          >
            <Icon size={20} />
            <span>{name}</span>
          </button>
        );
      })}
      <button
        className={inMore ? "active" : ""}
        aria-haspopup="dialog"
        aria-expanded={more}
        onClick={() => setMore(true)}
      >
        <Ellipsis size={20} />
        <span>{ru.nav.more}</span>
      </button>
      <Dialog open={more} onOpenChange={setMore}>
        <DialogContent className="navigator nav-more">
          <DialogHeader>
            <DialogTitle>{ru.nav.more}</DialogTitle>
            <DialogDescription className="sr-only">{ru.nav.moreHint}</DialogDescription>
          </DialogHeader>
          {MORE_TABS.map((key) => tabs.find((t) => t.id === key)!).map(
            ({ id, name, icon: Icon }) => (
              <button
                key={id}
                className={tab === id ? "active" : ""}
                aria-current={tab === id ? "page" : undefined}
                onClick={() => {
                  setMore(false);
                  go(id);
                }}
              >
                <Icon size={20} />
                {name}
              </button>
            ),
          )}
          <InstallButton />
          <LogoutButton />
        </DialogContent>
      </Dialog>
    </nav>
  );
}

/** Sidebar, mode bar, page heading, footer and phone navigation shared by both modes. */
export function NavigatorFrame({
  mode,
  onMode,
  tab,
  go,
  name,
  action,
  error,
  footer,
  note,
  children,
  overlay,
}: {
  mode: NavMode;
  onMode: (m: NavMode) => void;
  tab: Tab;
  go: (t: Tab) => void;
  name: string;
  action?: ReactNode;
  error?: ReactNode;
  footer: string;
  /** Sidebar caption under the name; defaults to the mode's own note. */
  note?: string;
  children: ReactNode;
  overlay?: ReactNode;
}) {
  useFocusTarget(); // ?focus=<anchor>: an exact address scrolls to its block once it is on the screen
  const section = sectionOf(tab);
  const [planMore, setPlanMore] = useState(false);
  const inPlanMore = (PLAN_MORE as readonly Tab[]).includes(tab);
  const planButton = (view: Tab) => (
    <button
      key={view}
      data-tour={`plan-${view}`}
      className={tab === view ? "active" : ""}
      aria-current={tab === view ? "page" : undefined}
      onClick={() => go(view)}
    >
      {ru.tabs[view]}
    </button>
  );
  const accountLinks = tabs.filter((t) => t.id === "profile" || t.id === "faq");
  return (
    <div className={`navigator nav-app nav-mode-${mode}`}>
      <aside className="nav-rail">
        <a href="/navigator" className="nav-brand" aria-label={ru.brand.app}>
          <Brand />
        </a>
        <nav aria-label={ru.nav.railLabel}>
          {SECTIONS.map(({ key, name: label, tab: target }) => (
            <button
              key={key}
              className={section === key ? "active" : ""}
              aria-current={section === key ? "page" : undefined}
              onClick={() => go(target)}
            >
              <i aria-hidden="true" />
              {label}
            </button>
          ))}
        </nav>
        <div className="nav-account-block">
          {name && <strong data-testid="nav-account-name">{name}</strong>}
          <span>{note ?? (mode === "demo" ? ru.mode.demoNote : ru.mode.liveNoteStale)}</span>
          {accountLinks.map(({ id, name: label, icon: Icon }) => (
            <button
              key={id}
              className={tab === id ? "active" : ""}
              aria-current={tab === id ? "page" : undefined}
              onClick={() => go(id)}
            >
              <Icon size={18} />
              {label}
            </button>
          ))}
          <LogoutButton />
        </div>
      </aside>
      <div className="nav-workspace">
        <header className="nav-modebar">
          {demoEnabled() && <ModeSwitch mode={mode} onMode={onMode} />}
          {demoEnabled() && (
            <span className={`nav-mode-badge nav-mode-label-${mode}`} data-testid="nav-mode-label">
              {mode === "demo" ? ru.mode.demoBadge : ru.mode.liveBadge}
            </span>
          )}
        </header>
        <main className="nav-main">
          <div className="nav-page-heading">
            <h1>{section === "plan" ? ru.nav.plan : ru.tabs[tab]}</h1>
            {action}
          </div>
          {section === "plan" && (
            <nav className="nav-subnav" aria-label={ru.nav.planLabel}>
              {PLAN_MAIN.map(planButton)}
              <button
                type="button"
                className={inPlanMore ? "within" : ""}
                aria-expanded={planMore || inPlanMore}
                onClick={() => setPlanMore(!planMore)}
              >
                {ru.nav.more}
                <ChevronDown size={15} aria-hidden="true" />
              </button>
              {(planMore || inPlanMore) && (
                <div className="nav-subnav-more" data-tour="plan-more">{PLAN_MORE.map(planButton)}</div>
              )}
            </nav>
          )}
          {error}
          {children}
          <footer className="nav-footer">{footer}</footer>
        </main>
      </div>
      <PhoneBar tab={tab} go={go} />
      {overlay}
    </div>
  );
}
