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

/** The lines of a list while it loads: `rows` lines of `rowHeight` px, as tall as the loaded list will be. */
export function SkelRows({ rows = 3, rowHeight = 56 }: { rows?: number; rowHeight?: number }) {
  return (
    <div className="nv-skel-stack" aria-busy="true" role="status" aria-label="Загрузка">
      {Array.from({ length: rows }, (_, i) => (
        <Skel key={i} h={rowHeight} />
      ))}
    </div>
  );
}
