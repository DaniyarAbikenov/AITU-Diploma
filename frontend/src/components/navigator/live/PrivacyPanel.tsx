import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import { ru } from "@/i18n/ru";
import { signOut } from "@/lib/auth";
import { Panel } from "../shared";
import { FormError } from "./forms";
import { confirmed } from "./hooks";

const t = ru.privacy;

/** The person's data: export and erasure. Sign-in, password and access of other people are in SecurityPanel. */
export function PrivacyPanel({ email }: { email: string }) {
  const qc = useQueryClient();
  const exportJson = useMutation({
    mutationFn: async () => {
      const blob = new Blob([JSON.stringify(await api.exportMyData(), null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      Object.assign(document.createElement("a"), { href: url, download: "zapas-export.json" }).click();
      URL.revokeObjectURL(url);
    },
  });
  const wipe = useMutation({
    mutationFn: api.deleteAllData,
    onSuccess: async () => {
      await signOut();
      qc.clear();
      window.location.href = "/";
    },
  });
  return (
    <Panel title={t.title}>
      <p className="nav-small">{t.email(email)}</p>
      <p className="nav-small">{t.text}</p>
      <div className="nav-actions">
        <button
          className="nav-secondary"
          disabled={exportJson.isPending}
          onClick={() => exportJson.mutate()}
        >
          <Download size={16} /> {t.export}
        </button>
        <button
          className="nav-secondary nav-danger"
          disabled={wipe.isPending}
          onClick={() => confirmed(t.wipeConfirm) && wipe.mutate()}
        >
          <Trash2 size={16} /> {t.wipe}
        </button>
      </div>
      <FormError error={exportJson.error || wipe.error} />
    </Panel>
  );
}
