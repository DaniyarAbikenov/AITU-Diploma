import { createFileRoute } from "@tanstack/react-router";
import { LandingPage } from "@/pages/landing";
import { ru } from "@/shared/i18n/ru";
import { previewMeta } from "@/shared/lib/link-preview";
import { searchLinks } from "@/shared/lib/seo";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: previewMeta({ title: ru.titles.home, description: ru.titles.homeText, path: "/" }),
    links: searchLinks("/"),
  }),
  component: LandingPage,
});
