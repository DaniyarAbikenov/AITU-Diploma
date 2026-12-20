import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";

/** Explanations that used to sit under the numbers: one question, one answer, grouped by screen. */
export function FaqTab() {
  const t = ru.faq;
  return (
    <>
      <p className="nav-small">{t.intro}</p>
      {t.groups.map((g) => (
        <Panel key={g.title} title={g.title}>
          {g.items.map((x) => (
            <details key={x.q} className="nav-faq-item">
              <summary>{x.q}</summary>
              <p>{x.a}</p>
            </details>
          ))}
        </Panel>
      ))}
    </>
  );
}
