/** The companion from the "My path" frame. Decorative wherever the words next to it say the same. */
export function Companion({ size = 72 }: { size?: number }) {
  return (
    <svg
      className="nv-companion"
      width={size}
      height={size}
      viewBox="0 0 120 120"
      aria-hidden="true"
    >
      <circle
        cx="60"
        cy="60"
        r="48"
        fill="var(--nv-hero)"
        stroke="var(--nv-hero-line)"
        strokeWidth="8"
      />
      <circle cx="60" cy="60" r="36" fill="var(--nv-hero-paper)" />
      <rect x="53" y="2" width="14" height="22" rx="7" fill="var(--nv-amber)" />
      <circle cx="48" cy="54" r="4.5" fill="var(--nv-hero-ink)" />
      <circle cx="72" cy="54" r="4.5" fill="var(--nv-hero-ink)" />
      <circle cx="40" cy="68" r="5" fill="var(--nv-amber)" />
      <circle cx="80" cy="68" r="5" fill="var(--nv-amber)" />
      <path d="M49 68h22a11 9 0 0 1-22 0z" fill="var(--nv-hero-ink)" />
      <rect x="34" y="106" width="20" height="10" rx="5" fill="var(--nv-hero-ink)" />
      <rect x="66" y="106" width="20" height="10" rx="5" fill="var(--nv-hero-ink)" />
    </svg>
  );
}
