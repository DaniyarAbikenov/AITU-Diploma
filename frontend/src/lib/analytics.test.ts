import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { CONSENT_VERSION } from "@/i18n/legal";

const sent = () => (window.dataLayer ?? []).map((a) => Array.from(a as ArrayLike<unknown>));
const signedIn = (user: Record<string, unknown> = {}, extra: Record<string, unknown> = {}) =>
  sessionStorage.setItem(
    "fs_session",
    JSON.stringify({
      token: "t",
      onboarded: true,
      user: { id: "7", email: "a@b.kz", name: "Имя", consentVersion: CONSENT_VERSION, ...user },
      ...extra,
    }),
  );
/** A fresh copy of the modules: the session is cached inside them. */
const load = async () => {
  vi.resetModules();
  return import("./analytics");
};

beforeEach(() => {
  vi.stubEnv("VITE_GA_ID", "G-TEST1234");
  window.history.replaceState(null, "", "/navigator?tab=explain&n=secret&q=text");
});
afterEach(() => {
  vi.unstubAllEnvs();
  sessionStorage.clear();
  localStorage.clear();
  delete window.dataLayer;
  delete window.gtag;
  document.head.querySelectorAll("script").forEach((s) => s.remove());
});

describe("analytics", () => {
  it.each([
    ["no measurement id", () => (vi.stubEnv("VITE_GA_ID", ""), signedIn())],
    ["signed out", () => undefined],
    ["consent of the older text", () => signedIn({ consentVersion: "2026-12-08" })],
    ["refused", () => (signedIn(), localStorage.setItem("fln-analytics.7", "off"))],
    ["impersonation", () => signedIn({}, { back: { token: "a" } })],
    ["admin pages", () => (signedIn(), window.history.replaceState(null, "", "/admin"))],
  ])("sends and loads nothing: %s", async (_, arrange) => {
    arrange();
    const a = await load();
    a.trackScreen("home");
    a.track("sign_up");
    expect(window.dataLayer).toBeUndefined();
    expect(document.head.querySelector("script")).toBeNull();
  });

  it("tells Google a made-up address and nothing about the person", async () => {
    signedIn();
    const a = await load();
    a.trackScreen("explain");
    expect(document.head.querySelector("script")!.src).toContain("gtag/js?id=G-TEST1234");
    const all = JSON.stringify(sent());
    expect(all).toContain("/s/explain");
    for (const private_ of ["secret", "a@b.kz", "Имя", "user_id", "tab="])
      expect(all).not.toContain(private_);
    expect(sent().find((c) => c[0] === "config")![2]).toMatchObject({
      send_page_view: false,
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
    });
  });

  it("stops after a refusal", async () => {
    signedIn();
    const a = await load();
    a.track("sign_up");
    const before = sent().length;
    a.setChoice("7", "off");
    a.track("sign_up");
    expect(sent()).toHaveLength(before);
    expect((window as unknown as Record<string, boolean>)["ga-disable-G-TEST1234"]).toBe(true);
  });

  it("has the same consent version as the server", () => {
    expect(readFileSync("../backend/app/routers/auth.py", "utf8")).toContain(
      `CONSENT_VERSION = "${CONSENT_VERSION}"`,
    );
  });
});
