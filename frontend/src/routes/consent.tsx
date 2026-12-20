import { createFileRoute } from "@tanstack/react-router";
import { LegalPage } from "@/pages/legal/LegalPage";
import { dataConsent } from "@/shared/i18n/legal";

export const Route = createFileRoute("/consent")({
  head: () => ({ meta: [{ title: `${dataConsent.title} — Financial Life Navigator` }] }),
  component: () => <LegalPage doc={dataConsent} />,
});
