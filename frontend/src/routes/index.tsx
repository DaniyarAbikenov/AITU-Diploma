import { createFileRoute } from "@tanstack/react-router";
import { LandingPage } from "@/pages/landing";
import { ru } from "@/shared/i18n/ru";
import { previewMeta } from "@/shared/lib/link-preview";
import { todayIn } from "@/shared/lib/safe-to-spend";
import { searchLinks } from "@/shared/lib/seo";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: previewMeta({ title: ru.titles.home, description: ru.titles.homeText, path: "/" }),
    links: searchLinks("/"),
  }),
  // the day of the example comes from the server: around midnight the browser would count another one
  loader: () => ({ today: todayIn("Asia/Almaty") }),
  component: Landing,
});

function Landing() {
  return <LandingPage today={Route.useLoaderData().today} />;
}
