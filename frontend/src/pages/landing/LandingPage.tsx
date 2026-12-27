import { Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { LanguageSwitch } from "@/features/language";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { demoEnabled } from "@/shared/lib/env";
import "./landing.css";

/**
 * Marketing page. The numbers on it are one sample story (nine days to payday, 41 000 on the card)
 * and are marked as sample data on the page; the real screens take their numbers from the user's data.
 */
const SAMPLE = { card: 41000, pay: 6990, days: 9, need: 1800, free: 1979, fast: 5000, buy: 25000 };
const LEFT = SAMPLE.card - SAMPLE.pay;
const LIMIT = Math.round(LEFT / SAMPLE.days);
const fmt = (n: number) => n.toLocaleString("ru-RU").replace(/\u00a0/g, " ");
const money = (n: number) => `${fmt(n)} ₸`;

function Split() {
  const total = SAMPLE.need + SAMPLE.free;
  return (
    <div className="split" aria-hidden="true">
      <i className="need" style={{ width: `${(SAMPLE.need / total) * 100}%` }} />
      <i className="free" style={{ width: `${(SAMPLE.free / total) * 100}%` }} />
    </div>
  );
}

function Legend() {
  const t = ru.designV2.landing;
  return (
    <div className="legend num">
      <span>{t.need}</span>
      <span>{t.free}</span>
    </div>
  );
}

function Row({
  name,
  sub,
  value,
  strong,
}: {
  name: string;
  sub?: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div className={`row${strong ? " row-total" : ""}`}>
      <span>
        {strong ? <b>{name}</b> : name}
        {sub && <span className="sub">{sub}</span>}
      </span>
      <b className="num">{value}</b>
    </div>
  );
}

function Chart() {
  const t = ru.designV2.landing;
  const W = 340;
  const H = 210;
  const L = 44;
  const R = 14;
  const T = 14;
  const B = 26;
  const max = 35000;
  const min = -5000;
  const x = (d: number) => L + (d * (W - L - R)) / 9;
  const y = (v: number) => T + ((max - v) * (H - T - B)) / (max - min);
  const line = (rate: number) => {
    const p: string[] = [];
    for (let d = 0; d <= 9; d++) {
      const v = LEFT - rate * d;
      if (v < min) break;
      p.push(`${x(d)},${y(v)}`);
    }
    return p.join(" ");
  };
  const dayX = x(7);
  const dayY = y(LEFT - SAMPLE.fast * 7);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={t.chartAria}>
      {[0, 10000, 20000, 30000].map((v) => (
        <g key={v}>
          <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className={v === 0 ? "axis zero" : "axis"} />
          <text x={L - 6} y={y(v) + 4} textAnchor="end" className="tick">
            {`${v / 1000} ${t.chartThousands}`}
          </text>
        </g>
      ))}
      {[0, 3, 6, 9].map((d, i) => (
        <text
          key={d}
          x={x(d)}
          y={H - 8}
          textAnchor={d === 0 ? "start" : d === 9 ? "end" : "middle"}
          className="tick"
        >
          {t.chartDates[i]}
        </text>
      ))}
      <polyline points={line(LIMIT)} className="line-ok" />
      <polyline points={line(SAMPLE.fast)} className="line-risk" />
      <circle cx={dayX} cy={dayY} r={5} className="dot-risk" />
      <text x={dayX - 8} y={dayY + 22} textAnchor="end" className="tick-risk">
        {t.chartDay7}
      </text>
    </svg>
  );
}

function WhatIf() {
  const t = ru.designV2.landing;
  const [on, setOn] = useState(true);
  const value = on ? Math.round((LEFT - SAMPLE.buy) / SAMPLE.days) : LIMIT;
  return (
    <div className="app">
      <div className="top">
        <span>{t.p3Top}</span>
        <span>{t.p3When}</span>
      </div>
      <div className="cap">{t.p3Cap}</div>
      <div className="big num">
        {fmt(value)}
        <small>₸</small>
      </div>
      <div className="cap">{on ? t.p3NoteOn : t.p3NoteOff}</div>
      <div style={{ height: 18 }} />
      <button type="button" className="toggle" aria-pressed={on} onClick={() => setOn(!on)}>
        <span>{t.p3Buy}</span>
        <span className="num">{money(SAMPLE.buy)}</span>
      </button>
    </div>
  );
}

function Tabs() {
  const t = ru.designV2.landing;
  const [i, setI] = useState(0);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const go = (n: number, focus?: boolean) => {
    setI(n);
    if (focus) refs.current[n]?.focus();
  };
  const onKey = (e: React.KeyboardEvent, k: number) => {
    const n = t.tabs.length;
    const next =
      e.key === "ArrowRight"
        ? (k + 1) % n
        : e.key === "ArrowLeft"
          ? (k + n - 1) % n
          : e.key === "Home"
            ? 0
            : e.key === "End"
              ? n - 1
              : -1;
    if (next >= 0) {
      e.preventDefault();
      go(next, true);
    }
  };
  const panels = [
    { title: t.p1Title, text: t.p1Text },
    { title: t.p2Title, text: t.p2Text, fact: t.p2Fact },
    { title: t.p3Title, text: t.p3Text },
    { title: t.p4Title, text: t.p4Text },
    { title: t.p5Title, text: t.p5Text },
  ];
  const p = panels[i];
  return (
    <>
      <div className="tabs" role="tablist" aria-label={t.tabsLabel}>
        {t.tabs.map((name, k) => (
          <button
            key={name}
            ref={(el) => {
              refs.current[k] = el;
            }}
            type="button"
            role="tab"
            id={`ld-t${k}`}
            aria-controls={`ld-p${k}`}
            aria-selected={i === k}
            tabIndex={i === k ? 0 : -1}
            className="tab"
            onClick={() => go(k)}
            onKeyDown={(e) => onKey(e, k)}
          >
            {name}
          </button>
        ))}
      </div>
      <p className="sample sample-left">{t.screensSample}</p>
      <div
        className="panel"
        role="tabpanel"
        id={`ld-p${i}`}
        aria-labelledby={`ld-t${i}`}
        tabIndex={0}
      >
        <div>
          <h3>{p.title}</h3>
          <p>{p.text}</p>
          {p.fact && <div className="fact num">{p.fact}</div>}
        </div>
        <div className="stage">
          {i === 0 && (
            <div className="app">
              <div className="top">
                <span>{t.p1Date}</span>
                <span>{t.p1Payday}</span>
              </div>
              <div className="cap">{ru.designV2.landing.today}</div>
              <div className="big num">
                {fmt(LIMIT)}
                <small>₸</small>
              </div>
              <Split />
              <Legend />
              <div style={{ height: 18 }} />
              <Row name={t.onCard} value={money(SAMPLE.card)} />
              <Row name={t.paymentsUntil} sub={t.paymentsNames} value={`−${money(SAMPLE.pay)}`} />
              <Row name={t.leftFor} value={money(LEFT)} />
            </div>
          )}
          {i === 1 && (
            <div className="app">
              <div className="top">
                <span>{t.p2Top}</span>
                <span>{t.p2From}</span>
              </div>
              <Chart />
              <div className="legend" style={{ marginTop: 6 }}>
                <span>
                  <b className="k-ok">—</b> {t.perDay1}
                </span>
                <span>
                  <b className="k-risk">—</b> {t.perDay2}
                </span>
              </div>
            </div>
          )}
          {i === 2 && <WhatIf />}
          {i === 3 && (
            <div className="app">
              <div className="top">
                <span>{t.p4Top}</span>
                <span className="num">{t.p4Count}</span>
              </div>
              <Row name={t.p4Internet} sub={t.p4InternetDate} value={money(4500)} />
              <Row name={t.p4Yandex} sub={t.p4YandexDate} value={money(2490)} />
              <Row name={t.total} value={money(SAMPLE.pay)} />
            </div>
          )}
          {i === 4 && (
            <div className="app">
              <div className="top">
                <span>{t.p5Top}</span>
                <span>{t.perDay1}</span>
              </div>
              <Row name={t.p5Cash} value={money(SAMPLE.card)} />
              <Row name={t.p5Pay} value={`− ${money(SAMPLE.pay)}`} />
              <Row name={t.p5Left} value={money(LEFT)} />
              <Row name={t.p5Days} value={`÷ ${SAMPLE.days}`} />
              <Row name={t.p5Limit} value={money(LIMIT)} strong />
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function useScrolled() {
  const [s, setS] = useState(false);
  useEffect(() => {
    const f = () => setS(window.scrollY > 4);
    f();
    window.addEventListener("scroll", f, { passive: true });
    return () => window.removeEventListener("scroll", f);
  }, []);
  return s;
}

export function LandingPage() {
  const t = ru.designV2.landing;
  const session = useSession();
  const scrolled = useScrolled();
  const start = (
    <Link to={session ? "/navigator" : "/register"} className="btn">
      {session ? ru.brand.app : t.cta}
    </Link>
  );
  return (
    <div className="nv-land">
      <a className="skip" href="#main">
        {t.skip}
      </a>
      <header className={`site${scrolled ? " scrolled" : ""}`}>
        <nav className="menu">
          <a href="#top" rel="home">
            {ru.brand.name}
          </a>
          <a href="#features" className="menu-link">
            {t.navFeatures}
          </a>
          <a href="#how" className="menu-link">
            {t.navHow}
          </a>
          <a href="#data" className="menu-link">
            {t.navData}
          </a>
          <span className="menu-end">
            <span className="lang-head">
              <LanguageSwitch />
            </span>
            <Link to={session ? "/navigator" : "/login"} className="keep">
              {session ? ru.brand.app : ru.pub.login}
            </Link>
          </span>
        </nav>
      </header>

      <main id="main">
        <section className="hero">
          <h1 className="title" id="top">
            {t.titleA}
            <span>
              {t.titleB
                .split(/(41[\s\u00a0,.]?000)/)
                .map((part, i) => (i % 2 ? <em key={i}>{part}</em> : part))}
            </span>
          </h1>
          <div className="left">
            <p className="context">{t.context}</p>
            {start}
            {demoEnabled() && (
              <a href="/navigator?mode=demo" className="demo">
                {ru.pub.demo}
              </a>
            )}
          </div>
          <div className="work">
            <div className="mini" role="group" aria-label={t.miniAria}>
              <div className="k">{t.today}</div>
              <div className="v num">
                {fmt(LIMIT)}
                <small>₸</small>
              </div>
              <Split />
              <Legend />
              <div className="sample">{t.sample}</div>
            </div>
          </div>
        </section>

        <section className="dark" id="features">
          <div className="wrap">
            <div className="sec-head">
              <h2>{t.featuresTitle}</h2>
            </div>
            <Tabs />
          </div>
        </section>

        <section className="light how" id="how">
          <div className="wrap">
            <div className="sec-head">
              <h2>{t.howTitle}</h2>
            </div>
            <ol>
              {t.steps.map((s) => (
                <li key={s.name}>
                  <h3>{s.name}</h3>
                  <p>{s.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="dark d2 short" id="short">
          <div className="wrap cols">
            <div>
              <h2 className="line">{t.shortTitle}</h2>
              <div className="app">
                <div className="top">
                  <span>{t.shortTop}</span>
                  <span>{t.shortUntil}</span>
                </div>
                <div className="cap">{t.shortCap}</div>
                <div className="big num red">{t.shortDay}</div>
                <div className="row">
                  <span>{t.shortWill}</span>
                  <b className="num red">{`−${money(SAMPLE.fast * 7 - LEFT)}`}</b>
                </div>
                <div className="row">
                  <span>{t.shortEnough}</span>
                  <b className="num">{t.perDay1}</b>
                </div>
              </div>
            </div>
            <ul>
              {t.shortPoints.map((s) => (
                <li key={s.name}>
                  <b>{s.name}</b>
                  <span>{s.text}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="band priv" id="data">
          <div className="wrap cols">
            <h2>{t.privTitle}</h2>
            <dl>
              {t.priv.map((s) => (
                <div key={s.name}>
                  <dt>{s.name}</dt>
                  <dd>{s.text}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section className="faq" id="faq">
          <div className="wrap cols">
            <h2>{t.faqTitle}</h2>
            <div>
              {t.faq.map((f) => (
                <details key={f.q}>
                  <summary>{f.q}</summary>
                  <p>{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        <section className="dark close" id="start">
          <div className="wrap">
            <h2>{t.closeTitle}</h2>
            {start}
          </div>
        </section>
      </main>

      <footer className="dark">
        <div className="wrap">
          <span>{t.footerName}</span>
          <span className="fr">
            <span className="lang-foot">
              <LanguageSwitch />
            </span>
            <Link to={session ? "/navigator" : "/login"} className="flink">
              {session ? ru.brand.app : ru.pub.login}
            </Link>
            <span>{t.footerYear}</span>
          </span>
        </div>
      </footer>
    </div>
  );
}
