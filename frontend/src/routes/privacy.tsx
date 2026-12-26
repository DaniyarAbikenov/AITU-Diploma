import { createFileRoute } from "@tanstack/react-router";
import { LegalPage } from "@/pages/legal";
import { privacyPolicyOf } from "@/shared/i18n/legal";

export const Route = createFileRoute("/privacy")({
  head: () => ({ meta: [{ title: `${privacyPolicyOf().title} — Financial Life Navigator` }] }),
  component: () => <LegalPage doc={privacyPolicyOf()} />,
});
