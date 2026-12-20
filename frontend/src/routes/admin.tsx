import { createFileRoute, redirect } from "@tanstack/react-router";
import { PublicFrame } from "@/widgets/shell";
import { AdminPage } from "@/pages/admin";
import { sessionReady } from "@/shared/lib/auth";

export const Route = createFileRoute("/admin")({
  head: () => ({ meta: [{ title: "Администрирование — Financial Life Navigator" }] }),
  beforeLoad: async () => {
    if (typeof window !== "undefined" && !(await sessionReady())) throw redirect({ to: "/login" });
  },
  component: () => (
    <PublicFrame actions={<a href="/navigator">К приложению</a>}>
      <AdminPage />
    </PublicFrame>
  ),
});
