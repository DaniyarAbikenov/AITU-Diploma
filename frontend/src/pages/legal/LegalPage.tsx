import { ArrowLeft } from "lucide-react";
import type { LegalDoc } from "@/shared/i18n/legal";
import { ru } from "@/shared/i18n/ru";
import { goBack } from "@/shared/lib/pwa";
import { PublicFrame } from "@/widgets/shell";

export function LegalPage({ doc }: { doc: LegalDoc }) {
  return (
    <PublicFrame
      account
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
      <div className="nav-legal-layout">
        <nav className="nav-legal-toc" aria-label={doc.title}>
          <ul>
            {doc.sections.map((s, i) => (
              <li key={s.heading}>
                <a href={`#legal-${i}`}>{s.heading.replace(/^\d+\.\s*/, "")}</a>
              </li>
            ))}
          </ul>
        </nav>
        <article className="nav-panel nav-legal">
          <h1>{doc.title}</h1>
          <p className="nav-small">Редакция: {doc.updated}</p>
          {doc.sections.map((s, i) => (
            <section key={s.heading} id={`legal-${i}`}>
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
      </div>
    </PublicFrame>
  );
}
