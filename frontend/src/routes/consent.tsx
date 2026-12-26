import { createFileRoute } from "@tanstack/react-router";
import { LegalPage } from "@/pages/legal";
import { dataConsentOf } from "@/shared/i18n/legal";

export const Route = createFileRoute("/consent")({
  head: () => ({ meta: [{ title: `${dataConsentOf().title} — Financial Life Navigator` }] }),
  component: () => <LegalPage doc={dataConsentOf()} />,
});
