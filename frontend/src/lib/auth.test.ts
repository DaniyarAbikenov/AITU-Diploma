import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/** The real API mode: the sign-in is the server's httpOnly cookie, the page keeps no token. */
const load = async () => {
  vi.resetModules();
  return import("./auth");
};
const answer = (status: number, body: unknown = {}) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
const me = { id: "7", email: "a@b.kz", name: "Имя", city: "Алматы", currency: "KZT" };
const calls = () => vi.mocked(fetch).mock.calls.map(([url, init]) => [String(url), init ?? {}] as const);

beforeEach(() => {
  vi.stubEnv("VITE_API_MODE", "real");
  vi.stubGlobal("fetch", vi.fn());
  vi.stubGlobal("location", { ...window.location, assign: vi.fn() });
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("sign-in by cookie", () => {
  it("keeps no token, only who signed in and the CSRF token", async () => {
    vi.mocked(fetch).mockReturnValueOnce(answer(200, { token: null, csrf: "c1", user: me, onboarded: true }));
    const auth = await load();
    await auth.signIn("a@b.kz", "pw");
    const [url, init] = calls()[0];
    expect(url).toBe("/api/v1/auth/login");
    expect(init.credentials).toBe("include");
    const kept = sessionStorage.getItem("fs_session")!;
    expect(kept).not.toContain("token");
    expect(JSON.parse(kept)).toMatchObject({ csrf: "c1", user: { id: "7" } });
    expect(auth.csrfHeader()).toEqual({ "X-CSRF-Token": "c1" });
  });

  it("a new tab or the installed app started again asks the server who is signed in", async () => {
    vi.mocked(fetch).mockReturnValueOnce(answer(200, { csrf: "c2", user: me, onboarded: true }));
    const auth = await load();
    expect(auth.getSession()).toBeNull(); // not known yet
    const s = await auth.sessionReady();
    expect(s?.user.id).toBe("7");
    expect(calls()[0][0]).toBe("/api/v1/auth/session");
    expect(calls()[0][1].credentials).toBe("include");
    await vi.waitFor(() => expect(auth.getSession()?.csrf).toBe("c2"));
  });

  it("no cookie: signed out", async () => {
    vi.mocked(fetch).mockReturnValueOnce(answer(401));
    const auth = await load();
    expect(await auth.sessionReady()).toBeNull();
  });

  it("a tab signed in before the cookie moves its token into the cookie once", async () => {
    sessionStorage.setItem("fs_session", JSON.stringify({ token: "old-jwt", user: me, onboarded: true }));
    vi.mocked(fetch)
      .mockReturnValueOnce(answer(200, { csrf: "c3" }))
      .mockReturnValueOnce(answer(200, { csrf: "c3", user: me, onboarded: true }));
    const auth = await load();
    expect((await auth.sessionReady())?.csrf).toBe("c3");
    expect(calls()[0][0]).toBe("/api/v1/auth/cookie");
    expect((calls()[0][1].headers as Record<string, string>).Authorization).toBe("Bearer old-jwt");
    await vi.waitFor(() => expect(sessionStorage.getItem("fs_session")).not.toContain("old-jwt"));
  });

  it("sign-out sends the CSRF token and forgets the person", async () => {
    sessionStorage.setItem("fs_session", JSON.stringify({ csrf: "c4", user: me, onboarded: true }));
    vi.mocked(fetch).mockReturnValueOnce(answer(200, { ok: true }));
    const auth = await load();
    await auth.signOut();
    const [url, init] = calls()[0];
    expect(url).toBe("/api/v1/auth/logout");
    expect(init.headers).toEqual({ "X-CSRF-Token": "c4" });
    expect(auth.getSession()).toBeNull();
    expect(sessionStorage.getItem("fs_session")).toBeNull();
  });

  it("an administrator in someone's account goes back through the server", async () => {
    sessionStorage.setItem("fs_session", JSON.stringify({ csrf: "c5", user: me, onboarded: true, back: true }));
    const admin = { ...me, id: "1", role: "admin" };
    vi.mocked(fetch).mockReturnValueOnce(answer(200, { csrf: "c6", user: admin, onboarded: true }));
    const auth = await load();
    await auth.signOut();
    expect(calls()[0][0]).toBe("/api/v1/auth/back");
    expect(auth.getSession()).toMatchObject({ csrf: "c6", user: { id: "1" } });
    expect(auth.getSession()?.back).toBeUndefined();
    expect(window.location.assign).toHaveBeenCalledWith("/admin");
  });

  it("every API request goes with the cookie, a changing one with the CSRF token too", async () => {
    sessionStorage.setItem("fs_session", JSON.stringify({ csrf: "c7", user: me, onboarded: true }));
    vi.mocked(fetch).mockImplementation(() => answer(200, {}));
    vi.resetModules();
    const { http } = await import("@/api/client");
    await http("/me");
    await http("/me", { method: "PATCH", body: "{}" });
    const [[, get], [, patch]] = calls();
    expect(get.credentials).toBe("include");
    expect(get.headers).not.toHaveProperty("X-CSRF-Token");
    expect(get.headers).not.toHaveProperty("Authorization");
    expect(patch.credentials).toBe("include");
    expect(patch.headers).toHaveProperty("X-CSRF-Token", "c7");
  });
});
