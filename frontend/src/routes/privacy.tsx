import { createFileRoute } from "@tanstack/react-router";
import { LegalPage } from "@/pages/legal/LegalPage";
import { privacyPolicy } from "@/shared/i18n/legal";

export const Route = createFileRoute("/privacy")({
  head: () => ({ meta: [{ title: `${privacyPolicy.title} — Financial Life Navigator` }] }),
  component: () => <LegalPage doc={privacyPolicy} />,
});
