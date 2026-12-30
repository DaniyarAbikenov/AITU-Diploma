import { useSession } from "@/shared/lib/auth";
import { LiveNavigator } from "./LiveNavigator";
import { DayProvider } from "@/entities/day";
import "@/shared/styles/navigator.css";

/** The app of the signed-in user: the data comes from /api/v1, "today" is in their time zone. */
export function Navigator() {
  const session = useSession();
  return (
    <DayProvider>
      {/* undefined: the server is being asked who is signed in; the data loads meanwhile by the cookie */}
      <LiveNavigator signedIn={session !== null} />
    </DayProvider>
  );
}
