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
      <circle cx="60" cy="60" r="48" fill="#d9f18f" stroke="#a9cbbb" strokeWidth="8" />
      <circle cx="60" cy="60" r="36" fill="#f6f9dc" />
      <rect x="53" y="2" width="14" height="22" rx="7" fill="#f2bd58" />
      <circle cx="48" cy="54" r="4.5" fill="#12352b" />
      <circle cx="72" cy="54" r="4.5" fill="#12352b" />
      <circle cx="40" cy="68" r="5" fill="#f4c27e" />
      <circle cx="80" cy="68" r="5" fill="#f4c27e" />
      <path d="M49 68h22a11 9 0 0 1-22 0z" fill="#12352b" />
      <rect x="34" y="106" width="20" height="10" rx="5" fill="#12352b" />
      <rect x="66" y="106" width="20" height="10" rx="5" fill="#12352b" />
    </svg>
  );
}
