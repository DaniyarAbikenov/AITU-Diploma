import type { Tab } from "../model";

/** Where a screen used to repeat the lists: a short word and the way to the one place they are edited. */
export function PaymentsLink({
  title,
  text,
  go,
}: {
  title: string;
  text: string;
  go: (t: Tab) => void;
}) {
  return (
    <section className="nv-block nv-link-block" aria-label={title}>
      <h2>{title}</h2>
      <p>{text}</p>
      <div className="nav-actions">
        <button type="button" className="nav-secondary" onClick={() => go("payments")}>
          Платежи и доходы
        </button>
      </div>
    </section>
  );
}
