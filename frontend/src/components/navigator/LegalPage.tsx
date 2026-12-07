import type { LegalDoc } from "@/i18n/legal";
import { PublicFrame } from "./PublicFrame";

export function LegalPage({ doc }: { doc: LegalDoc }) {
  return (
    <PublicFrame>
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
