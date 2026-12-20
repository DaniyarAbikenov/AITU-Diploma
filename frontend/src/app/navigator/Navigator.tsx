import { useState } from "react";
import { useSession } from "@/shared/lib/auth";
import { DemoNavigator } from "./DemoNavigator";
import { LiveNavigator } from "./LiveNavigator";
import type { NavMode } from "@/widgets/shell/NavigatorFrame";
import { DayProvider } from "@/entities/day/DayDialog";
import { demoEnabled } from "@/shared/lib/env";
import { writeUrl } from "@/shared/routing/url-state";
import "@/shared/styles/navigator.css";

const MODE_KEY = "financial-life-navigator-mode";

function storedMode(): NavMode | null {
  if (!demoEnabled()) return "live"; // production: only the user's own data, whatever ?mode= or the stored choice says
  const fromUrl = new URLSearchParams(window.location.search).get("mode");
  if (fromUrl === "demo" || fromUrl === "live") return fromUrl;
  try {
    const v = window.localStorage.getItem(MODE_KEY);
    return v === "demo" || v === "live" ? v : null;
  } catch {
    return null;
  }
}

/**
 * FR-01: two separate modes. "Демо" is the fictional user in localStorage on a fixed date; "Мои данные" reads the
 * signed-in user's data from /api/v1 with today's date in their time zone. Nothing is copied between them.
 */
export function Navigator() {
  const session = useSession();
  const [chosen, setChosen] = useState<NavMode | null>(() =>
    typeof window === "undefined" ? null : storedMode(),
  );
  const mode: NavMode = !demoEnabled() ? "live" : (chosen ?? (session ? "live" : "demo"));
  const onMode = (m: NavMode) => {
    setChosen(m);
    // a reload or a shared link keeps the mode that is on screen
    writeUrl({ mode: m }, "replace");
    try {
      window.localStorage.setItem(MODE_KEY, m);
    } catch {
      /* the choice then lasts for this visit only */
    }
  };
  return (
    <DayProvider key={mode}>
      {mode === "demo" ? (
        <DemoNavigator onMode={onMode} />
      ) : (
        // undefined: the server is being asked who is signed in; the data loads meanwhile by the cookie
        <LiveNavigator onMode={onMode} signedIn={session !== null} />
      )}
    </DayProvider>
  );
}
