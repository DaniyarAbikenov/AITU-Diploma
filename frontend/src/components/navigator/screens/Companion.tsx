/** How the companion looks: calm by default, glad of an achievement, steady and kind when money is short. */
export type Mood = "neutral" | "happy" | "support";

/**
 * The companion: a round lime melon with a face and small feet. One light SVG, no files, colours from tokens.css.
 * Decorative wherever the words next to it say the same, so it is hidden from screen readers.
 * It moves only when `animated` is set (a slow blink and a breath); the stylesheet stills it under
 * prefers-reduced-motion. A shortage never gets confetti: "support" is a still, gentle face.
 */
export function Companion({
  size = 72,
  mood = "neutral",
  animated = false,
}: {
  size?: number;
  mood?: Mood;
  animated?: boolean;
}) {
  return (
    <svg
      className={`nv-companion ${mood}${animated ? " alive" : ""}`}
      width={size}
      height={size}
      viewBox="0 0 120 120"
      aria-hidden="true"
      focusable="false"
    >
      <g className="nv-mate-body">
        {/* feet */}
        <rect x="34" y="102" width="20" height="11" rx="5.5" fill="var(--nv-mate-ink)" />
        <rect x="66" y="102" width="20" height="11" rx="5.5" fill="var(--nv-mate-ink)" />
        {/* the melon with its ribs */}
        <ellipse cx="60" cy="60" rx="47" ry="44" fill="var(--nv-mate)" />
        <g fill="none" stroke="var(--nv-mate-shade)" strokeWidth="3" strokeLinecap="round">
          <path d="M60 17c-14 8-20 24-20 43s6 35 20 43" />
          <path d="M60 17c14 8 20 24 20 43s-6 35-20 43" />
        </g>
        <ellipse
          cx="38"
          cy="40"
          rx="9"
          ry="5"
          fill="var(--nv-surface)"
          opacity="0.35"
          transform="rotate(-30 38 40)"
        />
        {/* the stalk and a leaf */}
        <rect x="56" y="10" width="8" height="12" rx="4" fill="var(--nv-mate-leaf)" />
        <path d="M64 14c8-8 18-7 22-4-3 8-13 11-22 4z" fill="var(--nv-mate-leaf)" />
        {/* hands */}
        <circle cx="13" cy="70" r="7" fill="var(--nv-mate-shade)" />
        {mood === "support" ? (
          <circle className="nv-mate-wave" cx="108" cy="50" r="7" fill="var(--nv-mate-shade)" />
        ) : (
          <circle cx="107" cy="70" r="7" fill="var(--nv-mate-shade)" />
        )}
        {/* face */}
        <circle cx="42" cy="68" r="6" fill="var(--nv-mate-cheek)" opacity="0.55" />
        <circle cx="78" cy="68" r="6" fill="var(--nv-mate-cheek)" opacity="0.55" />
        {mood === "happy" ? (
          <g fill="none" stroke="var(--nv-mate-ink)" strokeWidth="4" strokeLinecap="round">
            <path d="M40 60q6-9 12 0" />
            <path d="M68 60q6-9 12 0" />
          </g>
        ) : (
          <g className="nv-mate-eyes" fill="var(--nv-mate-ink)">
            <circle cx="46" cy="58" r="5" />
            <circle cx="74" cy="58" r="5" />
          </g>
        )}
        {mood === "support" && (
          <g fill="none" stroke="var(--nv-mate-ink)" strokeWidth="3" strokeLinecap="round">
            <path d="M39 46q7-5 14-1" />
            <path d="M67 45q7-4 14 1" />
          </g>
        )}
        {mood === "happy" ? (
          <path d="M47 71h26a13 13 0 0 1-26 0z" fill="var(--nv-mate-ink)" />
        ) : mood === "support" ? (
          <path
            d="M51 74q9 5 18 0"
            fill="none"
            stroke="var(--nv-mate-ink)"
            strokeWidth="3.5"
            strokeLinecap="round"
          />
        ) : (
          <path
            d="M49 72q11 8 22 0"
            fill="none"
            stroke="var(--nv-mate-ink)"
            strokeWidth="3.5"
            strokeLinecap="round"
          />
        )}
      </g>
      {mood === "happy" && (
        <g fill="var(--nv-amber)">
          <path d="M104 18l2.5 6 6 2.5-6 2.5-2.5 6-2.5-6-6-2.5 6-2.5z" />
          <path d="M12 26l2 4.5 4.5 2-4.5 2-2 4.5-2-4.5-4.5-2 4.5-2z" />
        </g>
      )}
    </svg>
  );
}
