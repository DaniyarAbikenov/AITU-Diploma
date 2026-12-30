import { createFileRoute } from "@tanstack/react-router";
import { LegalPage } from "@/pages/legal";
import { dataConsentOf } from "@/shared/i18n/legal";
import { ru } from "@/shared/i18n/ru";
import { previewMeta } from "@/shared/lib/link-preview";
import { searchLinks } from "@/shared/lib/seo";

export const Route = createFileRoute("/consent")({
  head: () => ({
    meta: previewMeta({
      title: `${dataConsentOf().title} — Baiyz`,
      description: ru.titles.consentText,
      path: "/consent",
    }),
    links: searchLinks("/consent"),
  }),
  component: () => <LegalPage doc={dataConsentOf()} />,
});
