import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Trash2 } from "lucide-react";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { allowed, gaId, setChoice } from "@/shared/lib/analytics";
import { signOut, useSession } from "@/shared/lib/auth";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";
import { DataTransfer } from "./DataTransfer";
import { ResearchSharePanel } from "./ResearchSharePanel";

const t = ru.privacy;

/** The person's data: export and erasure. Sign-in, password and access of other people are in SecurityPanel. */
export function PrivacyPanel({ email }: { email: string }) {
  const qc = useQueryClient();
  const session = useSession();
  const [analytics, setAnalytics] = useState(() => allowed(session ?? null));
  const exportJson = useMutation({
    mutationFn: async () => {
      const blob = new Blob([JSON.stringify(await api.exportMyData(), null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      Object.assign(document.createElement("a"), {
        href: url,
        download: "zapas-export.json",
      }).click();
      URL.revokeObjectURL(url);
    },
  });
  const me = useQuery(q.me);
  const share = useMutation({
    mutationFn: (on: boolean) => api.updateMe({ shareCategoryVotes: on }),
    onSuccess: (u) => qc.setQueryData(q.me.queryKey, u),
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
      {gaId() && session && !session.back && (
        <label className="nav-checkbox">
          <input
            type="checkbox"
            checked={analytics}
            onChange={(e) => {
              setChoice(session.user.id, e.target.checked ? "on" : "off");
              setAnalytics(e.target.checked);
            }}
          />{" "}
          {ru.analytics.toggle}
        </label>
      )}
      {me.data && !session?.back && (
        <>
          <label className="nav-checkbox">
            <input
              type="checkbox"
              checked={me.data.shareCategoryVotes === true}
              disabled={share.isPending}
              onChange={(e) => share.mutate(e.target.checked)}
            />{" "}
            {t.shareVotes}
          </label>
          <p className="nav-small">{t.shareVotesText}</p>
        </>
      )}
      <ResearchSharePanel />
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
          onClick={async () => (await confirmed(t.wipeConfirm)) && wipe.mutate()}
        >
          <Trash2 size={16} /> {t.wipe}
        </button>
      </div>
      {!session?.back && <DataTransfer />}
      <FormError error={exportJson.error || wipe.error || share.error} />
    </Panel>
  );
}
