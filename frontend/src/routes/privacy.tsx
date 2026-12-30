import { createFileRoute } from "@tanstack/react-router";
import { LegalPage } from "@/pages/legal";
import { privacyPolicyOf } from "@/shared/i18n/legal";
import { ru } from "@/shared/i18n/ru";
import { previewMeta } from "@/shared/lib/link-preview";
import { searchLinks } from "@/shared/lib/seo";

export const Route = createFileRoute("/privacy")({
  head: () => ({
    meta: previewMeta({
      title: `${privacyPolicyOf().title} — Baiyz`,
      description: ru.titles.privacyText,
      path: "/privacy",
    }),
    links: searchLinks("/privacy"),
  }),
  component: () => <LegalPage doc={privacyPolicyOf()} />,
});
