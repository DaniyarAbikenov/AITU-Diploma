/** Coins that fly into the XP bar when experience is earned. Shorter than a second, silent, and absent when the
 * person turned animations off (in the app or in the system). */
const SPARKS = 9;
const TIME = 650;
const STEP = 25;

export function flyXp(enabled: boolean, doc: Document = document) {
  const win = doc.defaultView;
  if (!enabled || !win || win.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
  const target = doc.querySelector<HTMLElement>("[data-xp-target]");
  const box = target?.getBoundingClientRect();
  // the bar may be on another screen or scrolled away: then the coins leave through the top
  const onScreen = box && box.width > 0 && box.bottom > 0 && box.top < win.innerHeight;
  const to = onScreen
    ? { x: box.left + box.width / 2, y: box.top + box.height / 2 }
    : { x: win.innerWidth / 2, y: 0 };
  const from = { x: win.innerWidth / 2, y: win.innerHeight * 0.7 };
  const host = doc.querySelector(".navigator") ?? doc.body;
  for (let i = 0; i < SPARKS; i++) {
    const spark = doc.createElement("span");
    spark.className = "nv-xp-spark";
    spark.setAttribute("aria-hidden", "true");
    host.append(spark);
    const side = (i - (SPARKS - 1) / 2) * 18;
    const move = spark.animate?.(
      [
        { transform: `translate(${from.x}px, ${from.y}px) scale(0.6)`, opacity: 0 },
        {
          transform: `translate(${from.x + side}px, ${from.y - 60}px) scale(1.2)`,
          opacity: 1,
          offset: 0.3,
        },
        { transform: `translate(${to.x}px, ${to.y}px) scale(0.7)`, opacity: 0.9 },
      ],
      { duration: TIME, delay: i * STEP, easing: "ease-in", fill: "both" },
    );
    if (move) move.onfinish = () => spark.remove();
    else win.setTimeout(() => spark.remove(), TIME);
  }
}
