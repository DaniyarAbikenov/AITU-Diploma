import { Link } from "@tanstack/react-router";
import { DailyCalculator } from "@/features/daily-calculator";
import { LanguageSwitch } from "@/features/language";
import { LANGS, LANG_NAMES } from "@/shared/i18n/lang";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { AccountMenu } from "@/widgets/shell";
import "./landing.css";
import { BrandMark } from "@/shared/ui/BrandMark";
import { InstallButton } from "@/features/install";
import { telegramBot } from "@/shared/lib/env";
import { Send } from "lucide-react";
import { Situations } from "./Situations";
import { nb } from "./nb";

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
  const story = ru.landingStory;
  const bot = telegramBot();
  // the figure of the headline has its own colour and never breaks across lines
  const [before, figure = "", after = ""] = t.h1a.split(/(41[\s\u00a0,.]000)/);
  const punct = /^[.,]/.test(after) ? after[0] : "";
  const rest = after.slice(punct.length);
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
              {before}
              <span className="lp-figure">
                {figure.replace(/\s/g, "\u00a0")}
                {punct}
              </span>
              {rest} {t.h1b}
            </h1>
            <p className="lp-sub">{t.sub}</p>
            <div className="lp-cta-row">
              {cta}
              <InstallButton className="lp-link" />
            </div>
            <p className="lp-cta-note">{story.heroNote}</p>
          </div>
          <DailyCalculator id={CALC}>
            <Link to={session ? "/navigator" : "/register"} className="lp-btn lp-btn-wide">
              {session ? t.openApp : ru.dailyCalculator.next}
            </Link>
          </DailyCalculator>
        </section>
        <section className="lp-how-it" aria-labelledby="lp-steps">
          <p className="lp-kicker">{story.howKicker}</p>
          <h2 id="lp-steps">{story.howTitle}</h2>
          <p className="lp-lede">{story.howSub}</p>
          <div className="lp-step lp-step-main">
            <div>
              <h3>
                <b className="lp-num">1</b>
                {story.s1Title}
                <span className="lp-badge">{story.s1Badge}</span>
              </h3>
              <p className="lp-step-lead">{story.s1Lead}</p>
              <ol className="lp-substeps">
                {story.s1Steps.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ol>
              <InstallButton className="lp-btn lp-btn-install" />
              <div className="lp-tg">
                <p>{story.s1Telegram}</p>
                {bot && (
                  <a href={`https://t.me/${bot}`} target="_blank" rel="noopener noreferrer">
                    <Send size={15} aria-hidden="true" /> {story.s1TelegramLink}
                  </a>
                )}
              </div>
            </div>
            <div className="lp-phone" role="img" aria-label={story.phoneAria}>
              <p className="lp-phone-title">
                <BrandMark /> {story.phoneTitle}
              </p>
              <p className="lp-phone-loaded">{story.phoneLoaded}</p>
              <div className="lp-phone-card">
                <small>{story.phoneToday}</small>
                <b>{nb("2 466 ₸")}</b>
                <small>{story.phonePerDay}</small>
              </div>
              <p className="lp-phone-row">
                <span>{story.phoneCard}</span>
                <span>{nb("41 000 ₸")}</span>
              </p>
              <p className="lp-phone-row">
                <span>{story.phonePayments}</span>
                <span>{nb("−18 800 ₸")}</span>
              </p>
            </div>
          </div>
          <div className="lp-step-pair">
            <div className="lp-step">
              <h3>
                <b className="lp-num">2</b>
                {story.s2Title}
              </h3>
              <p>{story.s2Text}</p>
              <ul className="lp-tags">
                {story.s2Chips.map((x) => (
                  <li key={x}>{nb(x)}</li>
                ))}
              </ul>
            </div>
            <div className="lp-step">
              <h3>
                <b className="lp-num">3</b>
                {story.s3Title}
              </h3>
              <p>{story.s3Text}</p>
              <p className="lp-formula">{nb(story.s3Formula)}</p>
            </div>
          </div>
        </section>
        <Situations />
        <section className="lp-inside" aria-labelledby="lp-inside">
          <p className="lp-kicker">{t.inside}</p>
          <h2 id="lp-inside">{story.insideTitle}</h2>
          <p className="lp-lede">{story.insideSub}</p>
          <ol>
            {t.tiles.map(([title, text], k) => {
              const ex = story.examples[k];
              return (
                <li key={title}>
                  <div>
                    <span className="lp-idx">{String(k + 1).padStart(2, "0")}</span>
                    <h3>{title}</h3>
                    <p>{text}</p>
                  </div>
                  {ex && (
                    <div className="lp-example">
                      <p className="lp-label">{ex.label}</p>
                      {ex.lead && <p className="lp-ex-lead">{nb(ex.lead)}</p>}
                      {ex.big && <p className="lp-ex-big">{nb(ex.big)}</p>}
                      {ex.bar != null && (
                        <p className="lp-bar" aria-hidden="true">
                          <i style={{ width: `${ex.bar}%` }} />
                        </p>
                      )}
                      {ex.rows?.map(([name, value, bar]) => (
                        <p key={name} className={bar == null ? "lp-row" : "lp-row lp-row-bar"}>
                          <span>{name}</span>
                          <b>{nb(value)}</b>
                          {bar != null && (
                            <i aria-hidden="true">
                              <u style={{ width: `${bar}%` }} />
                            </i>
                          )}
                        </p>
                      ))}
                      {ex.note && <p className="lp-ex-note">{nb(ex.note)}</p>}
                    </div>
                  )}
                </li>
              );
            })}
          </ol>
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
