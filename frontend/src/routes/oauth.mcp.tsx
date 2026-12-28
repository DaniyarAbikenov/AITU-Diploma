import { createFileRoute } from "@tanstack/react-router";
import { McpConsent } from "@/pages/mcp-consent";

export const Route = createFileRoute("/oauth/mcp")({
  head: () => ({
    meta: [
      { title: "Доступ для ИИ-клиента — Financial Life Navigator" },
      { name: "robots", content: "noindex" },
    ],
  }),
  // the sign-in state and the address of the client are known only to the browser
  ssr: false,
  component: McpConsent,
});
