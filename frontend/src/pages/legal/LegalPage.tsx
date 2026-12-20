import { ArrowLeft } from "lucide-react";
import type { LegalDoc } from "@/shared/i18n/legal";
import { ru } from "@/shared/i18n/ru";
import { goBack } from "@/shared/lib/pwa";
import { PublicFrame } from "@/widgets/shell/PublicFrame";

export function LegalPage({ doc }: { doc: LegalDoc }) {
  return (
    <PublicFrame
      actions={
        // an installed window has no back button: this page is often opened from the consent question
        <button
          type="button"
          className="nav-secondary nav-standalone-only"
          onClick={() => goBack()}
        >
          <ArrowLeft size={16} aria-hidden="true" /> {ru.pwa.back}
        </button>
      }
    >
      <article className="nav-panel nav-legal">
        <h1>{doc.title}</h1>
        <p className="nav-small">Редакция: {doc.updated}</p>
        {doc.sections.map((s) => (
          <section key={s.heading}>
            <h2>{s.heading}</h2>
            {s.body.map((b, i) =>
              Array.isArray(b) ? (
                <ul key={i}>
                  {b.map((li) => (
                    <li key={li}>{li}</li>
                  ))}
                </ul>
              ) : (
                <p key={i}>{b}</p>
              ),
            )}
          </section>
        ))}
      </article>
    </PublicFrame>
  );
}
