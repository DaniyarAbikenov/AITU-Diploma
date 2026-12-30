import { useEffect, useRef } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { PublicFrame } from "@/widgets/shell";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { NOINDEX } from "@/shared/lib/seo";

export const Route = createFileRoute("/confirm-email")({
  head: () => ({ meta: [{ title: "Подтверждение почты — Baiyz" }, NOINDEX] }),
  component: Confirm,
});

const t = ru.pub;

/** Opening the link from the letter proves the address; it works once, so it is sent exactly one time per page load. */
function Confirm() {
  const sent = useRef(false);
  const confirm = useMutation({ mutationFn: api.confirmEmail });
  const { mutate } = confirm;
  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    const token = new URLSearchParams(window.location.search).get("token");
    mutate(token ?? "");
  }, [mutate]);
  return (
    <PublicFrame>
      <div className="nav-panel nav-public-card">
        <h1>{t.confirmTitle}</h1>
        {confirm.isSuccess ? (
          <p role="status">{t.confirmOk}</p>
        ) : confirm.isError ? (
          <p role="alert">{t.confirmBad}</p>
        ) : (
          <p>{t.confirmChecking}</p>
        )}
        <p className="nav-small">
          <Link to="/navigator">{t.continue}</Link>
        </p>
      </div>
    </PublicFrame>
  );
}
