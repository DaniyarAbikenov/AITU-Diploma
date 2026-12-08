import { createFileRoute } from "@tanstack/react-router";
import { Navigator } from "@/components/navigator/Navigator";
import { ru } from "@/i18n/ru";
function Pending() {
  return (
    <div className="navigator">
      <main className="nav-loading">{ru.common.loading}</main>
    </div>
  );
}

export const Route = createFileRoute("/navigator")({
  head: () => ({
    meta: [
      { title: "Financial Life Navigator — ваше финансовое будущее" },
      {
        name: "description",
        content:
          "Интерактивный демопрототип: цели, бюджет, прогноз, финансовая устойчивость и полезные привычки.",
      },
    ],
  }),
  // Everything here depends on what only the browser knows: the session, the stored mode, the open view in the
  // address, the screen width. A server render of it cannot match and React throws it away (error #418).
  ssr: false,
  pendingComponent: Pending,
  component: Navigator,
});
