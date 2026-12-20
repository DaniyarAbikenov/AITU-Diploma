import { createFileRoute, redirect } from "@tanstack/react-router";
import { PublicFrame } from "@/widgets/shell/PublicFrame";
import { AdminPage } from "@/pages/admin/AdminPage";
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
