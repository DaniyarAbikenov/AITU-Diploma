import { getLang } from "@/shared/i18n/lang";
import { LangSync } from "@/features/language";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Outlet,
  Link,
  createRootRouteWithContext,
  useRouter,
  useRouterState,
  HeadContent,
  Scripts,
  type ErrorComponentProps,
} from "@tanstack/react-router";
import { useEffect, type ReactNode, useLayoutEffect, useRef } from "react";

import { PublicFrame } from "@/widgets/shell";
import appCss from "../styles.css?url";
import { useSession } from "@/shared/lib/auth";
import { AnalyticsGate } from "@/widgets/notices";
import { SiteNotices } from "@/widgets/notices";
import { ConnectionBanner } from "@/widgets/notices";
import {
  listenForInstall,
  noteScreenChange,
  registerServiceWorker,
  reloadOnStaleParts,
} from "@/shared/lib/pwa";
import { screenKey } from "@/shared/lib/silent-update";
import { InstallNudge } from "@/features/install";
import { SupportWidget } from "@/features/support";
import { ImpersonationBanner } from "@/pages/admin";
import { ConfirmHost } from "@/shared/ui/confirm-dialog";
import { reportLovableError } from "@/shared/lib/lovable-error-reporting";
import { reportError, watchErrors } from "@/shared/lib/error-report";

function NotFoundComponent() {
  return (
    <PublicFrame>
      <div className="nav-panel nav-public-card">
        <h1>404</h1>
        <p>Такой страницы нет. Возможно, она переехала в Navigator.</p>
        <div className="nav-actions nv-error-actions">
          <Link to="/navigator" className="nav-primary">
            Открыть Navigator
          </Link>
          <Link to="/" className="nav-secondary">
            На главную
          </Link>
        </div>
      </div>
    </PublicFrame>
  );
}

function ErrorComponent({ error, reset }: ErrorComponentProps) {
  console.error(error);
  const router = useRouter();
  useEffect(() => {
    reportLovableError(error, { boundary: "tanstack_root_error_component" });
    reportError(error);
  }, [error]);
  return (
    <PublicFrame>
      <div className="nav-panel nav-public-card">
        <h1>Страница не загрузилась</h1>
        <p>Что-то пошло не так. Попробуйте ещё раз или вернитесь на главную.</p>
        <div className="nav-actions nv-error-actions">
          <button
            className="nav-primary"
            onClick={() => {
              router.invalidate();
              reset();
            }}
          >
            Повторить
          </button>
          <a href="/" className="nav-secondary">
            На главную
          </a>
        </div>
      </div>
    </PublicFrame>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      {
        name: "viewport",
        content:
          "width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content",
      },
      { title: "Financial Life Navigator — прогноз финансовой устойчивости" },
      {
        name: "description",
        content:
          "Загрузите выписку банка и узнайте, какие финансовые проблемы могут возникнуть и как ваши решения влияют на устойчивость.",
      },
      // installed app (public/manifest.webmanifest): the top of the window matches the white page
      { name: "theme-color", content: "#ffffff" },
      { name: "mobile-web-app-capable", content: "yes" },
      { name: "apple-mobile-web-app-capable", content: "yes" },
      { name: "apple-mobile-web-app-title", content: "Navigator" },
      { name: "apple-mobile-web-app-status-bar-style", content: "default" },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
    links: [
      {
        rel: "stylesheet",
        href: appCss,
      },
      { rel: "icon", href: "/favicon.ico", sizes: "48x48" },
      { rel: "icon", href: "/favicon-32.png", type: "image/png", sizes: "32x32" },
      { rel: "icon", href: "/favicon.svg", type: "image/svg+xml" },
      { rel: "apple-touch-icon", href: "/apple-touch-icon.png" },
      { rel: "manifest", href: "/manifest.webmanifest" },
      { rel: "preconnect", href: "https://fonts.googleapis.com" },
      { rel: "preconnect", href: "https://fonts.gstatic.com", crossOrigin: "anonymous" },
      {
        rel: "stylesheet",
        href: "https://fonts.googleapis.com/css2?family=Onest:wght@400;500;600;700;800&display=swap",
      },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
});

function RootShell({ children }: { children: ReactNode }) {
  return (
    <html lang={getLang()}>
      <head>
        <HeadContent />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  );
}

/** A change of screen is a safe moment for a new version to take over (lib/pwa.ts, no question asked). */
function ScreenWatch() {
  const screen = useRouterState({ select: (s) => screenKey(s.location.href) });
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    noteScreenChange();
  }, [screen]);
  return null;
}

function RootComponent() {
  const { queryClient } = Route.useRouteContext();
  const session = useSession();
  const userId = session === undefined ? undefined : (session?.user.id ?? null);
  const shown = useRef<string | null | undefined>(undefined);
  useEffect(() => watchErrors(), []);
  useEffect(() => {
    listenForInstall();
    reloadOnStaleParts();
    registerServiceWorker();
  }, []);
  // answers of one user are never shown to the next one in the same tab
  useLayoutEffect(() => {
    if (shown.current !== undefined && shown.current !== userId) queryClient.clear();
    shown.current = userId;
  }, [userId, queryClient]);

  return (
    <QueryClientProvider client={queryClient}>
      {/* Required: nested routes render here. Removing <Outlet /> breaks all child routes. */}
      <ImpersonationBanner />
      <SiteNotices>
        <Outlet />
      </SiteNotices>
      <ConnectionBanner />
      <div className="nav-notices">
        <InstallNudge />
      </div>
      <AnalyticsGate />
      <ConfirmHost />
      <SupportWidget />
      <LangSync />
      <ScreenWatch />
    </QueryClientProvider>
  );
}
