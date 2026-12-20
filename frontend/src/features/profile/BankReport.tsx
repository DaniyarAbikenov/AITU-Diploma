import { useRef, useState } from "react";
import { DialogActions } from "@/shared/ui/dialog";
import { useMutation } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { api } from "@/shared/api/client";
import type { ReportSection } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { reportHtml } from "@/shared/lib/bank-report";
import { Panel } from "@/shared/ui/shared";
import { FormError, Shell } from "@/features/forms/forms";

const t = ru.report;
const ALL: ReportSection[] = ["resilience", "income", "obligations", "capital"];

/** The report for a bank or a lender: the user picks sections, sees the document, prints it to PDF. No operations. */
export function BankReportPanel() {
  const [open, setOpen] = useState(false),
    [picked, setPicked] = useState<ReportSection[]>(ALL),
    [html, setHtml] = useState<string | null>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const build = useMutation({
    mutationFn: () => api.bankReport(ALL.filter((s) => picked.includes(s))),
    onSuccess: (r) => setHtml(reportHtml(r)),
  });
  const close = () => {
    setOpen(false);
    setHtml(null);
  };
  return (
    <Panel anchor="bank-report" title={t.title}>
      <button className="nav-secondary" onClick={() => setOpen(true)}>
        <FileText size={16} /> {t.open}
      </button>
      <Shell open={open} title={t.title} onClose={close}>
        {html === null ? (
          <form
            className="nav-form"
            onSubmit={(e) => {
              e.preventDefault();
              build.mutate();
            }}
          >
            {ALL.map((s) => (
              <label className="nav-checkbox" key={s}>
                <input
                  type="checkbox"
                  checked={picked.includes(s)}
                  onChange={(e) =>
                    setPicked(e.target.checked ? [...picked, s] : picked.filter((x) => x !== s))
                  }
                />
                {t.sections[s]}
              </label>
            ))}
            <DialogActions>
              <button className="nav-primary" disabled={!picked.length || build.isPending}>
                {build.isPending ? t.loading : t.build}
              </button>
              <FormError error={build.error} />
            </DialogActions>
          </form>
        ) : (
          <>
            <iframe
              ref={frame}
              title={t.title}
              srcDoc={html}
              sandbox="allow-same-origin allow-modals"
              style={{ width: "100%", height: "55vh", border: "1px solid GrayText" }}
            />
            <DialogActions>
              <button
                className="nav-primary"
                onClick={() => {
                  frame.current?.contentWindow?.focus();
                  frame.current?.contentWindow?.print();
                }}
              >
                {t.print}
              </button>
              <button className="nav-secondary" onClick={() => setHtml(null)}>
                {t.back}
              </button>
            </DialogActions>
          </>
        )}
      </Shell>
    </Panel>
  );
}
