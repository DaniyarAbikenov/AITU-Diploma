import { useState } from "react";
import type { DecisionTree, TreeNode } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatMoney } from "@/lib/format";
import { ancestors, branches, keyOf, layout, NODE_H, NODE_W } from "./tree-layout";

const t = ru.tree;
export const signed = (v: number) => `${v < 0 ? "−" : "+"}${formatMoney(Math.abs(v))}`;

export function TreeBoard({
  data,
  onPick,
}: {
  data: DecisionTree & { tree: TreeNode };
  onPick: (path: string[]) => void;
}) {
  const picked = data.selected?.path ?? [];
  // what the person opened or closed by hand; the rest follows the picked path
  const [manual, setManual] = useState<Record<string, boolean>>({});
  const auto = new Set(["", ...ancestors(picked)]);
  const open = new Set(branches(data.tree).filter((k) => manual[k] ?? auto.has(k)));
  const { nodes, links, width, height } = layout(data.tree, open);
  const moves = new Map(data.moves.map((m) => [m.id, m]));
  const onPath = (path: string[]) => path.every((id, i) => picked[i] === id);
  const all = (value: boolean) =>
    setManual(Object.fromEntries(branches(data.tree).map((k) => [k, value || k === ""] as const)));
  return (
    <>
      <div className="tr-tools">
        <button type="button" className="nav-secondary" onClick={() => all(true)}>
          {t.expand}
        </button>
        <button type="button" className="nav-secondary" onClick={() => all(false)}>
          {t.collapse}
        </button>
      </div>
      <div className="tr-scroll" role="group" aria-label={t.board} tabIndex={0}>
        <div className="tr-board" style={{ width, height }}>
          <svg width={width} height={height} aria-hidden="true">
            {links.map(({ from, to }) => {
              const x1 = from.x + NODE_W;
              const y1 = from.y + NODE_H / 2;
              const y2 = to.y + NODE_H / 2;
              const mid = (x1 + to.x) / 2;
              return (
                <path
                  key={keyOf(to.node.path)}
                  className={onPath(to.node.path) ? "tr-link tr-link-on" : "tr-link"}
                  d={`M${x1} ${y1}H${mid}V${y2}H${to.x}`}
                />
              );
            })}
          </svg>
          {nodes.map(({ node, x, y, open: isOpen }) => {
            const key = keyOf(node.path);
            const move = node.move ? moves.get(node.move) : null;
            const name = move?.title ?? data.shock.title;
            const selected = node.path.length > 0 && onPath(node.path);
            return (
              <div
                key={key || "root"}
                className="tr-node"
                style={{ left: x, top: y, width: NODE_W, height: NODE_H }}
              >
                <button
                  type="button"
                  className={`tr-card tr-${node.status}${selected ? " tr-on" : ""}`}
                  aria-pressed={key === keyOf(picked)}
                  onClick={() => onPick(node.path)}
                >
                  <strong>
                    {name}
                    {move?.specialist ? " ★" : ""}
                  </strong>
                  {move && (
                    <span className="tr-delta">
                      {[
                        move.monthly ? t.perMonth(signed(move.monthly)) : "",
                        move.once ? t.once(signed(move.once)) : "",
                      ]
                        .filter(Boolean)
                        .join(", ") || t.opens}
                      {key === keyOf(data.best) ? ` · ${t.best}` : ""}
                    </span>
                  )}
                  <span className="tr-status">
                    {node.gapMonth ? t.gapIn(node.gapMonth) : t.status[node.status]}
                  </span>
                  <span className="tr-delta">
                    {t.flow}: {signed(node.flow)}
                  </span>
                </button>
                {node.path.length > 0 && node.children.length > 0 && (
                  <button
                    type="button"
                    className="tr-toggle"
                    aria-expanded={isOpen}
                    aria-label={t.toggle(name)}
                    onClick={() => setManual((m) => ({ ...m, [key]: !isOpen }))}
                  >
                    {isOpen ? "−" : `+${node.children.length}`}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </>
  );
}
