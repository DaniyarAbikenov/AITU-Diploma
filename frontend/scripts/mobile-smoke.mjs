// Mobile smoke walk over the app screens with Chrome DevTools Protocol (no extra packages, Node 22+).
//   BASE=http://localhost:5174 SESSION=<session cookie value> node scripts/mobile-smoke.mjs [outDir] [device,device]
// Per device and screen: horizontal overflow, elements outside the viewport, tap targets < 44 px, text < 12 px,
// the bottom bar against the page's bottom padding; a screenshot goes to outDir. Exit code 1 when something overflows.
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";

const BASE = process.env.BASE ?? "http://localhost:5174";
const SESSION = process.env.SESSION ?? "";
const OUT = process.argv[2] ?? "docs/design-v2-compare/mobile";
const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const DEVICES = {
  "iphone-390x844": { w: 390, h: 844, dpr: 3, ua: "iPhone" },
  "iphone-375x667": { w: 375, h: 667, dpr: 2, ua: "iPhone" },
  "pixel-412x915": { w: 412, h: 915, dpr: 2.6, ua: "Android" },
  "small-320x568": { w: 320, h: 568, dpr: 2, ua: "Android" },
  "tablet-768x1024": { w: 768, h: 1024, dpr: 2, ua: "iPad" },
  "landscape-844x390": { w: 844, h: 390, dpr: 3, ua: "iPhone" },
  "tablet-800x1280": { w: 800, h: 1280, dpr: 2, ua: "iPad" },
  "ipad-air-820x1180": { w: 820, h: 1180, dpr: 2, ua: "iPad" },
  "ipad-pro-834x1194": { w: 834, h: 1194, dpr: 2, ua: "iPad" },
  "tablet-900x1200": { w: 900, h: 1200, dpr: 2, ua: "iPad" },
  "ipad-landscape-1024x768": { w: 1024, h: 768, dpr: 2, ua: "iPad" },
  "laptop-1100x800": { w: 1100, h: 800, dpr: 2, ua: "Mac" },
  "ipad-air-landscape-1180x820": { w: 1180, h: 820, dpr: 2, ua: "iPad" },
};
const PUBLIC = [
  ["landing", "/"],
  ["login", "/login"],
  ["register", "/register"],
];
const APP = [
  ["obzor", "/navigator"],
  ["plan-month", "/navigator?tab=month"],
  ["plan-dates", "/navigator?tab=dates"],
  ["plan-payments", "/navigator?tab=payments"],
  ["plan-forecast", "/navigator?tab=forecast"],
  ["operations", "/navigator?tab=transactions"],
  ["goals", "/navigator?tab=goals"],
  ["path", "/navigator?tab=quests"],
  ["savings", "/navigator?tab=savings"],
  ["profile", "/navigator?tab=profile"],
  ["faq", "/navigator?tab=faq"],
  ["more", "/navigator?tab=more"],
];
const only = process.argv[3]?.split(",");
const names = Object.keys(DEVICES).filter((d) => !only || only.includes(d));

const port = 9400 + Math.floor(Math.random() * 300);
const chrome = spawn(
  CHROME,
  [
    "--headless=new",
    `--remote-debugging-port=${port}`,
    `--user-data-dir=/tmp/mobile-smoke-${port}`,
    "--no-first-run",
  ],
  { stdio: "ignore" },
);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await sleep(2500);
const target = await (
  await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })
).json();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0;
const pending = new Map();
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id && pending.has(d.id)) pending.get(d.id)(d);
};
const call = (method, params = {}) =>
  new Promise((res) => {
    const i = ++id;
    pending.set(i, res);
    ws.send(JSON.stringify({ id: i, method, params }));
  });
const ev = async (expression) =>
  (await call("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result
    ?.result?.value;

const probe = `(() => {
  const vw = innerWidth, vh = innerHeight, out = {};
  const name = (e) => e.tagName.toLowerCase() + (e.className && typeof e.className === "string" ? "." + e.className.trim().split(/\\s+/).slice(0, 2).join(".") : "");
  const visible = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
  out.overflow = document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
  out.scrollWidth = document.documentElement.scrollWidth;
  const inScroller = (e) => { for (let p = e.parentElement; p; p = p.parentElement) { const s = getComputedStyle(p); if (/(auto|scroll)/.test(s.overflowX) && p.scrollWidth > p.clientWidth) return true; } return false; };
  const clipped = [...document.querySelectorAll("body *")].filter((e) => visible(e) && !inScroller(e) && getComputedStyle(e).position !== "fixed" && e.getBoundingClientRect().right > vw + 1 && e.getBoundingClientRect().left < vw);
  out.clipped = clipped.length; out.clippedSample = clipped.slice(0, 3).map(name);
  const taps = [...document.querySelectorAll("a[href],button,input:not([type=hidden]):not([type=checkbox]):not([type=radio]),select,textarea,[role=button],summary")].filter((e) => visible(e) && !e.closest("p,li > span") && !e.classList.contains("nv-day")).filter((e) => { const r = e.getBoundingClientRect(); return r.height < 43.5 || r.width < 43.5; });
  const bigEnough = (e) => { const r = e.getBoundingClientRect(); return r.height >= 43.5 || /^(a)$/i.test(e.tagName) && e.closest("p, small, li, footer, nav") };
  const small = taps.filter((e) => !bigEnough(e));
  out.smallTargets = small.length; out.smallTargetSample = small.slice(0, 4).map((e) => name(e) + " " + Math.round(e.getBoundingClientRect().width) + "x" + Math.round(e.getBoundingClientRect().height));
  const tiny = [...document.querySelectorAll("body *")].filter((e) => visible(e) && !e.closest("svg,canvas,.nav-bell-badge") && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 12);
  out.tinyText = tiny.length; out.tinySample = tiny.slice(0, 3).map((e) => name(e) + " " + getComputedStyle(e).fontSize);
  const head = [...document.querySelectorAll(".nav-top a, .nav-top button, .nav-top select, .nav-top [role=button]")].filter(visible);
  const hit = [];
  for (let i = 0; i < head.length; i++) for (let j = i + 1; j < head.length; j++) {
    if (head[i].contains(head[j]) || head[j].contains(head[i])) continue;
    const a = head[i].getBoundingClientRect(), b = head[j].getBoundingClientRect();
    if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) hit.push(name(head[i]) + " x " + name(head[j]));
  }
  out.headerOverlap = hit.length; out.headerOverlapSample = hit.slice(0, 3);
  out.headerOut = head.filter((e) => e.getBoundingClientRect().right > vw + 1).length;
  const bar = document.querySelector(".nav-bottom, .nav-tabbar, nav[aria-label*='Нижн']");
  if (bar && visible(bar)) { const m = document.querySelector("main"); out.bottomBar = Math.round(bar.getBoundingClientRect().height); out.mainPadBottom = m ? Math.round(parseFloat(getComputedStyle(m).paddingBottom)) : null; }
  const inputs = [...document.querySelectorAll("input:not([type=hidden]):not([type=checkbox]):not([type=radio]),select,textarea")].filter(visible).filter((e) => parseFloat(getComputedStyle(e).fontSize) < 16);
  out.smallInputs = inputs.length;
  return out;
})()`;

const rows = [];
for (const dev of names) {
  const d = DEVICES[dev];
  mkdirSync(`${OUT}/${dev}`, { recursive: true });
  await call("Emulation.setDeviceMetricsOverride", {
    width: d.w,
    height: d.h,
    deviceScaleFactor: 1,
    mobile: true,
  });
  await call("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
  for (const [pass, screens] of [
    ["public", PUBLIC],
    ["app", APP],
  ]) {
    await call("Network.enable");
    await call("Network.clearBrowserCookies");
    if (pass === "app" && SESSION)
      await call("Network.setCookie", { name: "session", value: SESSION, url: BASE });
    for (const [name, path] of screens) {
      await call("Page.navigate", { url: BASE + path });
      await sleep(3200);
      const r = (await ev(probe)) ?? {};
      const shot = await call("Page.captureScreenshot", {
        format: "jpeg",
        quality: 55,
        captureBeyondViewport: true,
        clip: {
          x: 0,
          y: 0,
          width: d.w,
          height: Math.min(3000, (await ev("document.documentElement.scrollHeight")) ?? d.h),
          scale: 1,
        },
      });
      if (shot.result?.data)
        writeFileSync(`${OUT}/${dev}/${name}.jpg`, Buffer.from(shot.result.data, "base64"));
      rows.push({ dev, name, ...r });
      console.log(
        dev.padEnd(18),
        name.padEnd(14),
        r.overflow ? "OVERFLOW" : "ok      ",
        "clip",
        r.clipped,
        "tap<44",
        r.smallTargets,
        "text<12",
        r.tinyText,
        "input<16",
        r.smallInputs,
        "hdr",
        r.headerOverlap + "/" + r.headerOut,
        r.bottomBar ? `bar ${r.bottomBar}/pad ${r.mainPadBottom}` : "",
      );
    }
  }
}
writeFileSync(`${OUT}/report.json`, JSON.stringify(rows, null, 1));
chrome.kill();
process.exit(rows.some((r) => r.overflow || r.headerOverlap || r.headerOut) ? 1 : 0);
