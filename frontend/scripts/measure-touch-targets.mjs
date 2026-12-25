// Measures the touch targets of the Navigator on a phone viewport (375x812, touch) and lists those under 44 px.
// Not part of the build and not a dependency: run it by hand with Playwright installed anywhere
// (`npm i playwright` in a scratch folder, then set PLAYWRIGHT_MODULE to its path), against a running dev server:
//   BASE=http://localhost:5173 PLAYWRIGHT_MODULE=/path/to/node_modules/playwright/index.mjs \
//   [CHROME=/path/to/chrome] [OUT=report.json] [QUERY="mode=demo"] [LOGIN_EMAIL=.. LOGIN_PASSWORD=..] node scripts/measure-touch-targets.mjs
// Inline links inside a sentence are listed separately: WCAG 2.2 (2.5.8) excepts them.

const MIN = 44;
const BASE = process.env.BASE ?? "http://localhost:5173";
const QUERY = process.env.QUERY ?? (process.env.LOGIN_EMAIL ? "" : "mode=demo");
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? "playwright");

const SCREENS = [
  ["Обзор", "tab=home"],
  ["План: месяц", "tab=month"],
  ["План: даты", "tab=dates"],
  ["План: платежи", "tab=payments"],
  ["План: прогноз", "tab=forecast"],
  ["Операции", "tab=transactions"],
  ["Операции: категории", "tab=transactions&view=categories"],
  ["Цели", "tab=goals"],
  ["Накопления", "tab=savings"],
  ["Путь", "tab=quests"],
  ["Ещё", "tab=more"],
  ["Профиль", "tab=profile"],
  ["FAQ", "tab=faq"],
  // third item: clicks made after the screen has opened (the «+» of the phone bar and its menu)
  ["Меню «+»", "tab=home", [".nav-plus-button"]],
  ["Окно: добавить вручную", "tab=home", [".nav-plus-button", "text=Добавить вручную"]],
  ["Окно: загрузить выписку", "tab=transactions", [".nav-plus-button", "text=Загрузить выписку"]],
];

const collect = () => {
  const SEL =
    "a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=tab], [role=link], [role=menuitem], [role=switch], [role=checkbox], [role=radio], label";
  const visible = (el) => {
    const s = getComputedStyle(el);
    if (s.visibility === "hidden" || s.display === "none" || +s.opacity === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0;
  };
  const out = [];
  for (const el of document.querySelectorAll(SEL)) {
    if (!visible(el)) continue;
    // A label only counts when it is the click area of a checkbox/radio/switch (its own control is hidden or tiny).
    if (el.tagName === "LABEL") {
      const c = el.querySelector("input[type=checkbox],input[type=radio]");
      if (!c) continue;
    }
    if (
      el.tagName === "INPUT" &&
      /checkbox|radio/.test(el.type) &&
      el.closest("label") &&
      visible(el.closest("label"))
    )
      continue;
    // Controls nested in another control are one target (the outer one).
    if (el.parentElement?.closest("button, a[href], summary, [role=button]")) continue;
    const r = el.getBoundingClientRect();
    // Effective target: the box plus a positioned ::after/::before that extends the hit area. Its containing block
    // is the element itself or its nearest positioned ancestor.
    let w = r.width;
    let h = r.height;
    for (const ps of ["::after", "::before"]) {
      const s = getComputedStyle(el, ps);
      if (s.content === "none" || s.position !== "absolute") continue;
      let cb = el;
      while (cb && getComputedStyle(cb).position === "static") cb = cb.parentElement;
      if (!cb) continue;
      const c = cb.getBoundingClientRect();
      const num = (v) => (v === "auto" ? NaN : parseFloat(v));
      const left = num(s.left);
      const right = num(s.right);
      const top = num(s.top);
      const bottom = num(s.bottom);
      const ew =
        Number.isFinite(left) && Number.isFinite(right)
          ? c.width - left - right
          : parseFloat(s.width);
      const eh =
        Number.isFinite(top) && Number.isFinite(bottom)
          ? c.height - top - bottom
          : parseFloat(s.height);
      if (ew > w) w = ew;
      if (eh > h) h = eh;
    }
    const inline =
      el.tagName === "A" &&
      getComputedStyle(el).display === "inline" &&
      !!el.parentElement &&
      [...el.parentElement.childNodes].some(
        (n) => n.nodeType === 3 && n.textContent.trim().length > 0,
      );
    const chrome = !!el.closest(
      ".nav-tabbar, .nav-bottombar, nav[aria-label], .nav-phonebar, .nav-sidebar, header",
    );
    out.push({
      tag: el.tagName.toLowerCase(),
      cls: String(el.className?.baseVal ?? el.className).slice(0, 70),
      text: (
        el.getAttribute("aria-label") ||
        el.textContent ||
        el.getAttribute("placeholder") ||
        ""
      )
        .trim()
        .replace(/\s+/g, " ")
        .slice(0, 40),
      w: Math.round(w * 10) / 10,
      h: Math.round(h * 10) / 10,
      inline,
      chrome,
    });
  }
  return out;
};

const browser = await chromium.launch(
  process.env.CHROME ? { executablePath: process.env.CHROME } : {},
);
const ctx = await browser.newContext({
  viewport: { width: 375, height: 812 },
  hasTouch: true,
  isMobile: true,
  deviceScaleFactor: 2,
});
const page = await ctx.newPage();
const report = [];
// The first-launch tour covers the screen and starts by itself on some views: measured as its own screen only if
// TOUR=1, otherwise treated as already seen.
if (process.env.TOUR !== "1")
  await page.addInitScript(() => {
    const get = Storage.prototype.getItem;
    Storage.prototype.getItem = function (k) {
      return String(k).startsWith("navigator.tourDone.") ? "1" : get.call(this, k);
    };
  });
if (process.env.LOGIN_EMAIL) {
  // Live mode: sign in once (test account of the local backend); the session cookie stays in the context.
  await page.goto(`${BASE}/login`);
  await page.waitForTimeout(3000); // hydration
  await page.fill("input[type=email]", process.env.LOGIN_EMAIL);
  await page.fill("input[type=password]", process.env.LOGIN_PASSWORD ?? "");
  await page.click("button[type=submit]");
  await page.waitForURL(/\/navigator/, { timeout: 15000 });
  await page.waitForTimeout(4000);
}
for (const [name, q, steps = [], dismiss] of SCREENS) {
  const address = `/navigator?${QUERY ? QUERY + "&" : ""}${q}`;
  if (process.env.LOGIN_EMAIL) {
    // A signed-in app opens the overview on a full load; switch screens the way the app does, through history.
    if (!page.url().includes("/navigator")) {
      await page.goto(`${BASE}/navigator`);
      await page.waitForTimeout(4000);
    }
    await page.evaluate((a) => {
      history.pushState(null, "", a);
      dispatchEvent(new PopStateEvent("popstate"));
    }, address);
  } else await page.goto(BASE + address);
  await page.waitForTimeout(Number(process.env.WAIT ?? 4000));
  if (!dismiss && (await page.locator(".nv-tour-veil").count())) {
    await page
      .getByRole("button", { name: "Пропустить" })
      .first()
      .click({ timeout: 3000 })
      .catch(() => {});
    await page.waitForTimeout(800);
  }
  for (const step of steps) {
    await page.click(step, { timeout: 8000 }).catch(async (e) => {
      console.log(`  step «${step}» failed on «${name}»: ${String(e.message).split("\n")[0]}`);
      if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/fail.png` });
    });
    await page.waitForTimeout(1200);
  }
  const els = await page.evaluate(collect);
  if (dismiss) {
    const b = page.getByRole("button", { name: dismiss });
    if (await b.count())
      await b
        .first()
        .click({ timeout: 3000 })
        .catch(() => {});
    await page.waitForTimeout(800);
  }
  if (process.env.SHOTS && process.env.TAG)
    await page.screenshot({
      path: `${process.env.SHOTS}/${process.env.TAG}-${name.replace(/[^\p{L}\d]+/gu, "_")}.png`,
    });
  if (steps.length) {
    await page.keyboard.press("Escape");
    await page.waitForTimeout(500);
  }
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  const small = els.filter((e) => Math.min(e.w, e.h) < MIN && !e.inline);
  const inlineSmall = els.filter((e) => Math.min(e.w, e.h) < MIN && e.inline);
  report.push({
    name,
    total: els.filter((e) => !e.inline).length,
    small,
    inlineSmall: inlineSmall.length,
    overflow,
  });
  console.log(
    `${name}: ${small.length} of ${els.filter((e) => !e.inline).length} under ${MIN}px` +
      (overflow > 0 ? `, horizontal overflow ${overflow}px` : "") +
      (inlineSmall.length ? `, inline links skipped: ${inlineSmall.length}` : ""),
  );
  for (const e of small)
    console.log(
      `    ${e.w}x${e.h}  ${e.tag}.${e.cls.split(" ")[0]}  «${e.text}»${e.chrome ? "  [chrome]" : ""}`,
    );
}
const sum = report.reduce((a, r) => [a[0] + r.small.length, a[1] + r.total], [0, 0]);
console.log(`\nTotal: ${sum[0]} of ${sum[1]} under ${MIN}px (repeated chrome counted per screen)`);
if (process.env.OUT)
  (await import("node:fs")).writeFileSync(process.env.OUT, JSON.stringify(report, null, 1));
await browser.close();
