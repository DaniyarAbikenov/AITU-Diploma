import { createFileRoute, redirect } from "@tanstack/react-router";
import { PublicFrame } from "@/components/navigator/PublicFrame";
import { AdminPage } from "@/components/admin/AdminPage";
import { getToken } from "@/lib/auth";

export const Route = createFileRoute("/admin")({
  head: () => ({ meta: [{ title: "Администрирование — Financial Life Navigator" }] }),
  beforeLoad: () => {
    if (typeof window !== "undefined" && !getToken()) throw redirect({ to: "/login" });
  },
  component: () => (
    <PublicFrame actions={<a href="/navigator">К приложению</a>}>
      <AdminPage />
    </PublicFrame>
  ),
});
