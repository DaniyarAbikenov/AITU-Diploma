import { describe, expect, it } from "vitest";
import { isServerPath, routeOf, staleCaches, storable } from "../../../sw/policy.js";

const ORIGIN = "https://navigator.example";
const req = (
  path: string,
  {
    method = "GET",
    mode = "cors",
    auth = false,
  }: { method?: string; mode?: string; auth?: boolean } = {},
) => ({
  url: path.startsWith("http") ? path : ORIGIN + path,
  method,
  mode,
  headers: { has: (name: string) => auth && name.toLowerCase() === "authorization" },
});

describe("service worker: what is kept and what is not touched", () => {
  it("never touches the API and the health check, whatever the request", () => {
    for (const path of ["/api/v1/me", "/api/v1/transactions?month=2026-12", "/api", "/healthz"]) {
      expect(isServerPath(new URL(ORIGIN + path).pathname)).toBe(true);
      expect(routeOf(req(path), ORIGIN)).toBeNull();
      expect(routeOf(req(path, { mode: "navigate" }), ORIGIN)).toBeNull();
      expect(routeOf(req(path, { method: "POST" }), ORIGIN)).toBeNull();
    }
  });
  it("never touches other hosts: the API elsewhere, fonts, analytics", () => {
    for (const url of [
      "https://api.navigator.example/api/v1/me",
      "https://fonts.googleapis.com/css2?family=Onest",
      "https://fonts.gstatic.com/s/onest/v1/abcdefgh123.woff2",
      "https://www.googletagmanager.com/gtag/js?id=G-1",
      "https://navigator.example.evil.test/assets/index-abcdefgh.js",
    ])
      expect(routeOf(req(url), ORIGIN)).toBeNull();
  });
  it("keeps only built files with a hash in the name", () => {
    expect(routeOf(req("/assets/index-B4x9_kQz.js"), ORIGIN)).toBe("asset");
    expect(routeOf(req("/assets/styles-Cq1x2Zt9.css"), ORIGIN)).toBe("asset");
    // no hash, a query, another folder, a request with a token: not kept
    expect(routeOf(req("/assets/index.js"), ORIGIN)).toBeNull();
    expect(routeOf(req("/assets/index-B4x9_kQz.js?v=1"), ORIGIN)).toBeNull();
    expect(routeOf(req("/favicon.svg"), ORIGIN)).toBeNull();
    expect(routeOf(req("/sw.js"), ORIGIN)).toBeNull();
    expect(routeOf(req("/manifest.webmanifest"), ORIGIN)).toBeNull();
    expect(routeOf(req("/assets/index-B4x9_kQz.js", { auth: true }), ORIGIN)).toBeNull();
  });
  it("pages go to the network (with the offline page as the fallback), other methods are not touched", () => {
    expect(routeOf(req("/navigator?tab=home", { mode: "navigate" }), ORIGIN)).toBe("navigate");
    expect(routeOf(req("/navigator", { mode: "navigate", auth: true }), ORIGIN)).toBeNull();
    expect(routeOf(req("/login", { method: "POST" }), ORIGIN)).toBeNull();
    expect(routeOf(req("/navigator", { method: "PUT", mode: "navigate" }), ORIGIN)).toBeNull();
  });
  it("only POST /share-target of our own origin is a shared file", () => {
    expect(routeOf(req("/share-target", { method: "POST", mode: "navigate" }), ORIGIN)).toBe(
      "share",
    );
    expect(
      routeOf(req("https://other.example/share-target", { method: "POST" }), ORIGIN),
    ).toBeNull();
  });
  it("stores only complete answers of our own server", () => {
    expect(storable({ status: 200, type: "basic" })).toBe(true);
    expect(storable({ status: 404, type: "basic" })).toBe(false);
    expect(storable({ status: 206, type: "basic" })).toBe(false);
    expect(storable({ status: 0, type: "opaque" })).toBe(false);
    expect(storable({ status: 200, type: "cors" })).toBe(false);
    expect(storable(null)).toBe(false);
  });
  it("removes our caches of other versions and nothing else", () => {
    expect(
      staleCaches(
        [
          "navigator-shell-1",
          "navigator-assets-1",
          "navigator-shell-2",
          "navigator-assets-2",
          "other",
        ],
        ["navigator-shell-2", "navigator-assets-2"],
      ),
    ).toEqual(["navigator-shell-1", "navigator-assets-1"]);
  });
});
