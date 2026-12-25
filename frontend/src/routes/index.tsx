import { createFileRoute, Link } from "@tanstack/react-router";
import { PublicFrame } from "@/widgets/shell";
import { ru } from "@/shared/i18n/ru";
import { useSession } from "@/shared/lib/auth";
import { demoEnabled } from "@/shared/lib/env";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Navigator — сколько можно потратить сегодня" },
      { name: "description", content: ru.pub.landingText },
      { property: "og:title", content: "Navigator" },
      { property: "og:description", content: ru.pub.landingTitle },
    ],
  }),
  component: Landing,
});

function Landing() {
  const session = useSession();
  const t = ru.pub;
  const start = (
    <Link to={session ? "/navigator" : "/register"} className="nav-primary">
      {session ? ru.brand.app : t.landingCta}
    </Link>
  );
  return (
    <PublicFrame
      actions={
        session ? (
          <Link to="/navigator" className="nav-primary">
            {ru.brand.app}
          </Link>
        ) : (
          <Link to="/login" className="nav-secondary">
            {t.login}
          </Link>
        )
      }
    >
      <section className="nv-ld-hero">
        <div className="nv-ld-copy">
          <h1>{t.landingTitle}</h1>
          <p>{t.landingText}</p>
          <div className="nav-actions nv-landing-actions">
            {start}
            {demoEnabled() && (
              <a href="/navigator?mode=demo" className="nv-ld-demo">
                {t.demo}
              </a>
            )}
          </div>
        </div>
        <div className="nv-ld-frame">
          <img className="nv-ld-shot" src="/landing/app.png" alt={t.landingShotAlt} />
        </div>
      </section>

      <section className="nv-ld-stories">
        {t.landingStories.map((s) => (
          <p key={s}>{s}</p>
        ))}
      </section>

      <section className="nv-ld-close">
        <p>{t.landingClose}</p>
        {start}
      </section>
    </PublicFrame>
  );
}
