import { useState, type KeyboardEvent } from "react";
import { devLogsAllowed, devLogsOn, setDevLogs } from "@/shared/lib/calc-log";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { GeneralSection } from "@/features/profile";
import { useUrlParam } from "@/shared/routing/url-state";
import { StaffLink } from "@/features/profile";
import { SecurityPanel } from "@/features/profile";
import type { LiveProps } from "@/shared/model/types";
import { FinanceSection } from "./FinanceSection";

const SECTIONS = ["general", "security", "finance", "data"] as const;

type Section = (typeof SECTIONS)[number];

/** The open section lives in ?section=; the old address /navigator?tab=profile#security still opens "Безопасность". */
function useSection(): [Section, (s: Section) => void] {
  const [raw, set] = useUrlParam("section", "general");
  const legacy =
    typeof window !== "undefined" && window.location.hash === "#security" ? "security" : null;
  const value = SECTIONS.find((x) => x === raw) ?? legacy ?? "general";
  return [value, (v) => set(v)];
}

export function LiveProfile(props: LiveProps) {
  const { me } = props;
  const [section, setSection] = useSection();
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    const next = SECTIONS[(SECTIONS.indexOf(section) + step + SECTIONS.length) % SECTIONS.length];
    setSection(next);
    document.getElementById(`profile-tab-${next}`)?.focus();
    e.preventDefault();
  };
  return (
    <>
      <div className="nav-profile-tabs" role="tablist" aria-label={ru.prof.nav} onKeyDown={onKey}>
        {SECTIONS.map((k) => (
          <button
            key={k}
            id={`profile-tab-${k}`}
            role="tab"
            type="button"
            aria-selected={section === k}
            aria-controls="profile-panel"
            tabIndex={section === k ? 0 : -1}
            className="nav-secondary"
            onClick={() => setSection(k)}
          >
            {ru.prof.tabs[k]}
          </button>
        ))}
      </div>
      <div id="profile-panel" role="tabpanel" aria-labelledby={`profile-tab-${section}`}>
        {section === "general" && (
          <>
            <GeneralSection me={me} notify={props.notify} />
            {props.startTour && (
              <Panel title={ru.tour.profileTitle}>
                <button type="button" className="nav-secondary" onClick={props.startTour}>
                  {ru.tour.replay}
                </button>
              </Panel>
            )}
            <StaffLink role={me.role} />
            {devLogsAllowed() && <DevPanel />}
          </>
        )}
        {section === "security" && (
          <SecurityPanel email={me.email} emailVerified={me.emailVerified} />
        )}
        {section === "finance" && <FinanceSection {...props} />}
        {section === "data" && <SecurityPanel email={me.email} part="data" />}
      </div>
    </>
  );
}

/** Developer switches (never in a production build): the calculation log on «Откуда это число». */
function DevPanel() {
  const [on, setOn] = useState(devLogsOn);
  return (
    <Panel title={ru.dev.title}>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={on}
          onChange={(e) => {
            setDevLogs(e.target.checked);
            setOn(e.target.checked);
          }}
        />
        {ru.dev.logs}
      </label>
      <p className="nx-meta">{ru.dev.logsHint}</p>
    </Panel>
  );
}
