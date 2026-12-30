import { Link } from "@tanstack/react-router";
import { DailyCalculator } from "@/features/daily-calculator";
import { LanguageSwitch } from "@/features/language";
import { LANGS, LANG_NAMES } from "@/shared/i18n/lang";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { AccountMenu } from "@/widgets/shell";
import "./landing.css";
import { BrandMark } from "@/shared/ui/BrandMark";

const CALC = "calc";

/** Marketing page. The card on the right is a working calculator that opens with the example of the headline. */
export function LandingPage() {
  const t = ru.landingV3;
  const session = useSession();
  // signed in: to the app; otherwise to the calculator on this page, no account is asked for
  const cta = session ? (
    <Link to="/navigator" className="lp-btn">
      {t.cta}
    </Link>
  ) : (
    <a
      href={`#${CALC}`}
      className="lp-btn"
      onClick={(e) => {
        e.preventDefault();
        const field = document.getElementById(CALC);
        field?.focus({ preventScroll: true });
        field?.closest("section")?.scrollIntoView({ block: "start" });
      }}
    >
      {t.cta}
    </a>
  );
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
            {!session && <p className="lp-cta-note">{t.ctaNote}</p>}
          </div>
          <DailyCalculator id={CALC}>
            <Link to={session ? "/navigator" : "/register"} className="lp-btn lp-btn-wide">
              {session ? t.openApp : ru.dailyCalculator.next}
            </Link>
          </DailyCalculator>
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
        {/* plain links, not only the list in the header: a search robot finds the other languages by them */}
        <nav className="lp-langs" aria-label="Язык · Тіл · Language">
          {LANGS.map((l) => (
            <a key={l} href={`/?lang=${l}`} hrefLang={l} lang={l}>
              {LANG_NAMES[l]}
            </a>
          ))}
        </nav>
      </footer>
    </div>
  );
}
