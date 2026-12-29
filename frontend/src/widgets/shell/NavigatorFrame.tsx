import { tap } from "@/shared/lib/haptics";
import { useTelegramBack } from "@/shared/lib/telegram";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowLeftRight,
  ChevronLeft,
  Compass,
  Database,
  FlaskConical,
  LogOut,
  RefreshCw,
} from "lucide-react";
import * as Popover from "@radix-ui/react-popover";
import { useQueryClient } from "@tanstack/react-query";
import { ru } from "@/shared/i18n/ru";
import { demoEnabled } from "@/shared/lib/env";
import { signOut, useSession } from "@/shared/lib/auth";
import { PlusMenu, type PlusActions } from "./PlusMenu";
import { ALL_OPEN, useFeatures, type FeatureView } from "@/shared/lib/features";
import { useFocusTarget } from "@/shared/routing/url-state";
import { useMediaQuery } from "@/shared/lib/media";
import { RateWidget } from "@/features/rate";
import { useRefresh } from "@/features/refresh";
import { AddMenu, AddMenuHold } from "./AddMenu";
import {
  MORE_TABS,
  PHONE_SECTIONS,
  phoneSectionOf,
  PLAN_VIEWS,
  SECTIONS,
  sectionOf,
  tabs,
  type Go,
  type Tab,
} from "@/shared/model/model";
import { BrandMark } from "@/shared/ui/BrandMark";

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

/** Ends the session here and on the server: under "Questions and answers" in the sidebar, on «Ещё» on a phone. */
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

/** A field that opens the on-screen keyboard: the bar gets out of its way. */
const typing = (el: Element | null) =>
  !!el?.matches(
    'textarea, [contenteditable="true"], input:not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([type="file"]):not([type="button"]):not([type="submit"])',
  );

function useTyping() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const check = () => setOn(typing(document.activeElement));
    const later = () => setTimeout(check, 0); // the focus has not arrived at the next element yet
    document.addEventListener("focusin", check);
    document.addEventListener("focusout", later);
    return () => {
      document.removeEventListener("focusin", check);
      document.removeEventListener("focusout", later);
    };
  }, []);
  return on;
}

/** The phone's bottom bar: three sections and «Ещё», with the «+» of adding data in the middle. */
function PhoneBar({
  tab,
  go,
  plus,
  features,
}: {
  tab: Tab;
  go: Go;
  plus?: PlusActions;
  features: FeatureView;
}) {
  const [adding, setAdding] = useState(false);
  const hidden = useTyping();
  useEffect(() => setAdding(false), [tab]);
  const section = phoneSectionOf(tab);
  const places = PHONE_SECTIONS.filter((s) => features.open(s.tab));
  const half = Math.ceil(places.length / 2);
  const item = ({ key, name, icon: Icon, tab: target }: (typeof PHONE_SECTIONS)[number]) => {
    const active = section === key;
    return (
      <button
        key={key}
        className={active ? "active" : ""}
        aria-current={active ? "page" : undefined}
        onClick={() => {
          setAdding(false);
          if (!active) tap();
          go(target);
        }}
      >
        <Icon size={20} />
        <span>{name}</span>
      </button>
    );
  };
  return (
    <nav
      className={`nav-bar${adding ? " adding" : ""}${hidden ? " typing" : ""}`}
      aria-label={ru.nav.phoneLabel}
    >
      {places.slice(0, half).map(item)}
      {plus && <PlusMenu actions={plus} open={adding} onOpen={setAdding} />}
      {places.slice(half).map(item)}
    </nav>
  );
}

/** Sidebar, mode bar, page heading and phone navigation shared by both modes. */
export function NavigatorFrame({
  mode,
  onMode,
  tab,
  go,
  name,
  action,
  badge,
  error,
  note,
  children,
  overlay,
  plus,
  signedOut = false,
  bell,
  addPending = false,
}: {
  mode: NavMode;
  onMode: (m: NavMode) => void;
  tab: Tab;
  go: Go;
  name: string;
  action?: ReactNode;
  /** A mark in the header that holds for every view (out-of-date data). */
  badge?: ReactNode;
  error?: ReactNode;
  /** Sidebar caption under the name; defaults to the mode's own note. */
  note?: string;
  children: ReactNode;
  overlay?: ReactNode;
  /** What the phone's «+» offers; absent: no «+» (an observer, the data still loading). */
  plus?: PlusActions;
  /** Nothing to move between without a sign-in: the phone has no bottom bar then. */
  signedOut?: boolean;
  /** The notification centre: only the person's own data has one. */
  bell?: ReactNode;
  /** The «+» comes with the data: its place is held until then. */
  addPending?: boolean;
}) {
  useFocusTarget(); // ?focus=<anchor>: an exact address scrolls to its block once it is on the screen
  const mine = useFeatures();
  const features = mode === "live" ? mine : ALL_OPEN;
  const section = sectionOf(tab);
  // the Mini App's back arrow: a view under «Ещё» goes back to it, any other but the first goes to the first
  const back = useMemo(
    () =>
      signedOut || tab === "home" ? null : () => go(MORE_TABS.includes(tab) ? "more" : "home"),
    [signedOut, tab, go],
  );
  useTelegramBack(back);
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
  const refresh = useRefresh();
  const accountLinks = tabs.filter((t) => t.id === "profile" || t.id === "faq");
  const phone = useMediaQuery("(max-width: 650px)");
  const initial = (name.trim()[0] ?? "").toUpperCase();
  // from 1100 px the rates sit in the top bar; narrower, they and the calculator move into the account menu
  const wide = useMediaQuery("(min-width: 1100px)");
  const [ratesOpen, setRatesOpen] = useState(false);
  const rates = features.on("rates_widget");
  const extras = (
    <>
      {rates && wide && <RateWidget />}
      {bell}
    </>
  );
  return (
    <div className={`navigator nav-app nav-mode-${mode}`}>
      <header className="nav-top">
        <div className="nav-top-in">
          <a href="/navigator" className="nav-brand" aria-label={ru.brand.app}>
            <BrandMark />
            <span className="nav-brand-word">{ru.brand.name}</span>
          </a>
          <nav className="nav-top-links" aria-label={ru.nav.railLabel}>
            {SECTIONS.filter((s) => features.open(s.tab)).map(
              ({ key, name: label, tab: target }) => (
                <button
                  key={key}
                  className={section === key ? "active" : ""}
                  aria-current={section === key ? "page" : undefined}
                  onClick={() => go(target)}
                >
                  {label}
                </button>
              ),
            )}
          </nav>
          <div className="nav-top-end">
            {phone ? bell : extras}
            {!phone &&
              (plus ? <AddMenu actions={plus} /> : (action ?? (addPending && <AddMenuHold />)))}
            {!signedOut && (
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
                  <Popover.Content
                    className="navigator nav-account-menu"
                    align="end"
                    sideOffset={8}
                  >
                    {name && <strong>{name}</strong>}
                    {(note ?? mode === "demo") && <span>{note ?? ru.mode.demoNote}</span>}
                    {demoEnabled() && (
                      <div className="nav-account-mode">
                        <ModeSwitch mode={mode} onMode={onMode} />
                      </div>
                    )}
                    {mode === "live" && (
                      <button
                        type="button"
                        disabled={refresh.isPending}
                        onClick={() => refresh.mutate()}
                        title={ru.refresh.tip}
                      >
                        <RefreshCw size={18} aria-hidden="true" />
                        {refresh.isPending ? ru.refresh.running : ru.refresh.label}
                      </button>
                    )}
                    {rates && !wide && (
                      <Popover.Close asChild>
                        <button type="button" onClick={() => setRatesOpen(true)}>
                          <ArrowLeftRight size={18} aria-hidden="true" />
                          {ru.fx.calculatorLabel}
                        </button>
                      </Popover.Close>
                    )}
                    {accountLinks.map(({ id, name: label, icon: Icon }) => (
                      <Popover.Close asChild key={id}>
                        <button
                          className={tab === id ? "active" : ""}
                          aria-current={tab === id ? "page" : undefined}
                          onClick={() => go(id)}
                        >
                          <Icon size={18} />
                          {label}
                        </button>
                      </Popover.Close>
                    ))}
                    <LogoutButton />
                  </Popover.Content>
                </Popover.Portal>
              </Popover.Root>
            )}
          </div>
        </div>
      </header>
      {rates && !wide && <RateWidget dialog={{ open: ratesOpen, onOpenChange: setRatesOpen }} />}
      <div className="nav-workspace">
        {demoEnabled() && mode === "demo" && (
          <header className="nav-modebar">
            <span className="nav-mode-badge nav-mode-label-demo" data-testid="nav-mode-label">
              {ru.mode.demoChip}
            </span>
          </header>
        )}
        <main className="nav-main">
          {MORE_TABS.includes(tab) && (
            <button type="button" className="nav-text-button nav-back" onClick={() => go("more")}>
              <ChevronLeft size={18} aria-hidden="true" /> {ru.nav.back}
            </button>
          )}
          <div className="nav-page-heading">
            <h1>{section === "plan" ? ru.nav.plan : ru.tabs[tab]}</h1>
            {tab === "home" && mode === "live" && (
              <span className="nav-page-date">{ru.designV2.today(new Date())}</span>
            )}
            {badge}
          </div>
          {section === "plan" && (
            <nav className="nav-subnav" aria-label={ru.nav.planLabel}>
              {PLAN_VIEWS.map(planButton)}
            </nav>
          )}
          {error}
          {children}
        </main>
      </div>
      {!signedOut && <PhoneBar tab={tab} go={go} plus={plus} features={features} />}
      {overlay}
    </div>
  );
}
