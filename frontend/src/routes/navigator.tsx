import { createFileRoute } from "@tanstack/react-router";
import { Navigator } from "@/app/navigator/Navigator";
import { PageSkeleton } from "@/shared/ui/kit";
import { ru } from "@/shared/i18n/ru";
import { NOINDEX } from "@/shared/lib/seo";
function Pending() {
  return (
    <div className="navigator">
      <main className="nav-loading">
        <PageSkeleton />
      </main>
    </div>
  );
}

export const Route = createFileRoute("/navigator")({
  head: () => ({
    meta: [
      { title: ru.titles.navigator },
      {
        name: "description",
        content: ru.titles.navigatorText,
      },
      NOINDEX,
    ],
  }),
  // Everything here depends on what only the browser knows: the session, the stored mode, the open view in the
  // address, the screen width. A server render of it cannot match and React throws it away (error #418).
  ssr: false,
  pendingComponent: Pending,
  component: Navigator,
});
