import type { CSSProperties } from "react";

/** A loading shape with a fixed size: put it where the real thing will be and give it the real thing's height. */
export function Skel({
  w = "100%",
  h = 16,
  r,
  style,
}: {
  w?: number | string;
  h?: number | string;
  r?: number;
  style?: CSSProperties;
}) {
  return (
    <span
      className="nv-skel"
      aria-hidden
      style={{ width: w, height: h, borderRadius: r, ...style }}
    />
  );
}
