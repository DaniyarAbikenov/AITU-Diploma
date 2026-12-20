import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/** The real API mode: the sign-in is the server's httpOnly cookie, the page keeps no token. */
const load = async () => {
  vi.resetModules();
  return import("./auth");
};
const answer = (status: number, body: unknown = {}) =>
  Promise.resolve(
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );
const me = { id: "7", email: "a@b.kz", name: "Имя", city: "Алматы", currency: "KZT" };
const calls = () =>
  vi.mocked(fetch).mock.calls.map(([url, init]) => [String(url), init ?? {}] as const);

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
    vi.mocked(fetch).mockReturnValueOnce(
      answer(200, { token: null, csrf: "c1", user: me, onboarded: true }),
    );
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
    sessionStorage.setItem(
      "fs_session",
      JSON.stringify({ token: "old-jwt", user: me, onboarded: true }),
    );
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
    sessionStorage.setItem(
      "fs_session",
      JSON.stringify({ csrf: "c5", user: me, onboarded: true, back: true }),
    );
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
    const { http } = await import("@/shared/api/client");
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

describe("a tab whose session another tab replaced", () => {
  const stale = () =>
    answer(403, {
      status: 403,
      detail: "Страница устарела: обновите её и повторите",
      code: "csrf",
    });
  const start = async () => {
    sessionStorage.setItem(
      "fs_session",
      JSON.stringify({ csrf: "old", user: me, onboarded: true }),
    );
    vi.resetModules();
    const { http } = await import("@/shared/api/client");
    return { http, auth: await import("./auth") };
  };
  const token = (i: number) => (calls()[i][1].headers as Record<string, string>)["X-CSRF-Token"];

  it("takes the new token of the same person and repeats the request once", async () => {
    vi.mocked(fetch)
      .mockReturnValueOnce(stale())
      .mockReturnValueOnce(answer(200, { csrf: "new", user: me, onboarded: true }))
      .mockReturnValueOnce(answer(200, { ok: true }));
    const { http, auth } = await start();
    expect(await http("/me", { method: "PATCH", body: '{"name":"X"}' })).toEqual({ ok: true });
    expect(calls().map(([u]) => u)).toEqual(["/api/v1/me", "/api/v1/auth/session", "/api/v1/me"]);
    expect(token(0)).toBe("old");
    expect(token(2)).toBe("new");
    expect(calls()[2][1].body).toBe('{"name":"X"}');
    expect(auth.getSession()?.csrf).toBe("new");
  });

  it("someone else signed in: nothing is repeated and the tab keeps its own session", async () => {
    vi.mocked(fetch)
      .mockReturnValueOnce(stale())
      .mockReturnValueOnce(
        answer(200, { csrf: "theirs", user: { ...me, id: "8" }, onboarded: true }),
      );
    const { http, auth } = await start();
    await expect(http("/me", { method: "PATCH", body: "{}" })).rejects.toMatchObject({
      status: 403,
      detail: expect.stringContaining("другим аккаунтом"),
    });
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(auth.getSession()).toMatchObject({ csrf: "old", user: { id: "7" } });
  });

  it("a second refusal after the new token is not repeated again", async () => {
    vi.mocked(fetch)
      .mockReturnValueOnce(stale())
      .mockReturnValueOnce(answer(200, { csrf: "new", user: me, onboarded: true }))
      .mockReturnValueOnce(stale());
    const { http } = await start();
    await expect(http("/me", { method: "PATCH", body: "{}" })).rejects.toMatchObject({
      status: 403,
    });
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("another 403 does not ask for the session", async () => {
    vi.mocked(fetch).mockReturnValueOnce(answer(403, { detail: "Нет доступа" }));
    const { http, auth } = await start();
    await expect(http("/me", { method: "PATCH", body: "{}" })).rejects.toMatchObject({
      status: 403,
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(auth.getSession()?.csrf).toBe("old");
  });

  it("an upload is repeated with the same file and a fresh timeout", async () => {
    vi.mocked(fetch)
      .mockReturnValueOnce(stale())
      .mockReturnValueOnce(answer(200, { csrf: "new", user: me, onboarded: true }))
      .mockReturnValueOnce(answer(200, { ok: true }));
    const { http } = await start();
    const body = new FormData();
    body.append("file", new Blob(["%PDF"]), "a.pdf");
    await http("/imports/preview", { method: "POST", body });
    expect(calls()[2][1].body).toBe(body);
    expect(calls()[2][1].signal).not.toBe(calls()[0][1].signal);
    expect(token(2)).toBe("new");
  });
});
