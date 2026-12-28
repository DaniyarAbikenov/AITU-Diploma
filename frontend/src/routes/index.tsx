import { createFileRoute } from "@tanstack/react-router";
import { LandingPage } from "@/pages/landing";
import { ru } from "@/shared/i18n/ru";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: ru.titles.home },
      { name: "description", content: ru.pub.landingText },
      { property: "og:title", content: "Navigator" },
      { property: "og:description", content: ru.pub.landingTitle },
    ],
  }),
  component: LandingPage,
});
