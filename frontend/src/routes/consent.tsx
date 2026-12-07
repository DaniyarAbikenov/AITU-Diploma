import { createFileRoute } from "@tanstack/react-router";
import { LegalPage } from "@/components/navigator/LegalPage";
import { dataConsent } from "@/i18n/legal";

export const Route = createFileRoute("/consent")({
  head: () => ({ meta: [{ title: `${dataConsent.title} — Financial Life Navigator` }] }),
  component: () => <LegalPage doc={dataConsent} />,
});
