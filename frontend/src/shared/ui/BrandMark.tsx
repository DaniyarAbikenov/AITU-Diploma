/** The Baiyz mark: a "b" with a coin in its bowl, on a green tile. One drawing for the header, the rail and the landing. */
export function BrandMark({ size = 30 }: { size?: number }) {
  return (
    <svg
      className="brand-mark"
      viewBox="0 0 64 64"
      width={size}
      height={size}
      aria-hidden="true"
      focusable="false"
    >
      <rect width="64" height="64" rx="14" fill="#0a6150" />
      <rect x="17" y="9" width="9" height="46" rx="4.5" fill="#fff" />
      <circle cx="38" cy="38" r="12.5" fill="none" stroke="#fff" strokeWidth="8" />
      <circle cx="38" cy="38" r="3.6" fill="#b5dfd4" />
    </svg>
  );
}
