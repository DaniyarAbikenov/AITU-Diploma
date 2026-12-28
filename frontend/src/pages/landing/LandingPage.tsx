import { Link } from "@tanstack/react-router";
import { LanguageSwitch } from "@/features/language";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { AccountMenu } from "@/widgets/shell";
import "./landing.css";
import { BrandMark } from "@/shared/ui/BrandMark";

/**
 * Marketing page. The card on the right is one worked example (marked as an example): the money, the payments and the
 * days are constants of this file and the limit is calculated from them the way the app calculates it.
 */
const EXAMPLE = { card: 485_000, rent: 145_000, utilities: 32_900, salary: 550_000, days: 28 };
const PAYMENTS = EXAMPLE.rent + EXAMPLE.utilities;
const LEFT = EXAMPLE.card - PAYMENTS;
const LIMIT = Math.floor(LEFT / EXAMPLE.days);
const fmt = (n: number) => n.toLocaleString("ru-RU").replace(/\u00a0/g, " ");
const money = (n: number) => `${fmt(n)} ₸`;

export function LandingPage() {
  const t = ru.landingV3;
  const session = useSession();
  const start = session ? "/navigator" : "/register";
  const cta = (
    <Link to={start} className="lp-btn">
      {t.cta}
    </Link>
  );
  const rows: { name: string; note?: string; value: string; plus?: boolean }[] = [
    { name: t.today, value: money(EXAMPLE.card) },
    { name: t.rent, value: `−${money(EXAMPLE.rent)}` },
    { name: t.utilities, value: `−${money(EXAMPLE.utilities)}` },
    { name: t.salary, note: t.salaryNote, value: `+${money(EXAMPLE.salary)}`, plus: true },
  ];
  const [a, b] = [t.h1a, t.h1b];
  return (
    <div className="lp">
      <a className="lp-skip" href="#main">
        {ru.designV2.landing.skip}
      </a>
      <header className="lp-top">
        <Link to="/" className="lp-brand" rel="home">
          <BrandMark />
          <span className="lp-brand-word">{t.brand}</span>
        </Link>
        <div className="lp-top-end">
          <LanguageSwitch />
          <AccountMenu
            signedOut={
              <Link to="/login" className="lp-btn lp-btn-quiet">
                {t.login}
              </Link>
            }
          />
        </div>
      </header>
      <main id="main">
        <section className="lp-hero">
          <div>
            <h1>
              {a} {b}
            </h1>
            <p className="lp-sub">{t.sub}</p>
            {cta}
          </div>
          <aside className="lp-card" aria-label={t.exampleAria}>
            <p className="lp-card-title">{t.cardTitle}</p>
            <p className="lp-card-amount">{money(LIMIT)}</p>
            <p className="lp-card-unit">{t.perDay}</p>
            <p className="lp-card-until">{t.until}</p>
            <ul>
              {rows.map((r) => (
                <li key={r.name}>
                  <span>
                    {r.name}
                    {r.note && <small>{r.note}</small>}
                  </span>
                  <b className={r.plus ? "plus" : undefined}>{r.value}</b>
                </li>
              ))}
            </ul>
            <p className="lp-card-formula">
              {t.formula
                .replace("{card}", money(EXAMPLE.card))
                .replace("{pay}", money(PAYMENTS))
                .replace("{left}", money(LEFT))}
            </p>
          </aside>
        </section>
        <section className="lp-says">
          <p>{t.saturday}</p>
          <p>{t.insurance}</p>
        </section>
        <section className="lp-inside" aria-labelledby="lp-inside">
          <h2 id="lp-inside">{t.inside}</h2>
          <ul>
            {t.tiles.map(([title, text]) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ul>
        </section>
        <section className="lp-pair">
          <div className="lp-free">
            <h2>{t.freeTitle}</h2>
            <p>{t.freeA}</p>
            <p>{t.freeB}</p>
          </div>
          <div className="lp-how">
            <h2>{t.howTitle}</h2>
            <p>{t.howText}</p>
            <Link to="/privacy">{t.howLink}</Link>
          </div>
        </section>
        <section className="lp-close">
          <h2>{t.closing}</h2>
          {cta}
        </section>
      </main>
      <footer className="lp-foot">
        <Link to="/privacy">{t.privacy}</Link>
        <Link to="/consent">{t.consent}</Link>
      </footer>
    </div>
  );
}
