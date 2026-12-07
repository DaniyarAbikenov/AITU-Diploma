import type { TreeNode } from "@/api/types";

export const NODE_W = 212;
export const NODE_H = 112;
const COL = 246;
const ROW = 122;
const PAD = 12;

export const keyOf = (path: string[]) => path.join("/");

export interface Placed {
  node: TreeNode;
  x: number;
  y: number;
  open: boolean;
}

/** Left-to-right layout: a leaf (or a closed branch) takes a row, a parent sits between its first and last child. */
export function layout(root: TreeNode, open: Set<string>) {
  const nodes: Placed[] = [];
  const links: { from: Placed; to: Placed }[] = [];
  let rows = 0;
  let depth = 0;
  const walk = (node: TreeNode): Placed => {
    const level = node.path.length;
    depth = Math.max(depth, level);
    const isOpen = node.children.length > 0 && open.has(keyOf(node.path));
    const kids = isOpen ? node.children.map(walk) : [];
    const y = kids.length ? (kids[0]!.y + kids[kids.length - 1]!.y) / 2 : PAD + rows++ * ROW;
    const placed = { node, x: PAD + level * COL, y, open: isOpen };
    nodes.push(placed);
    kids.forEach((to) => links.push({ from: placed, to }));
    return placed;
  };
  walk(root);
  return {
    nodes,
    links,
    width: PAD * 2 + depth * COL + NODE_W,
    height: PAD * 2 + rows * ROW - (ROW - NODE_H),
  };
}

/** Keys of the nodes that must be open for a path to be on the board. */
export const ancestors = (path: string[]) => path.map((_, i) => keyOf(path.slice(0, i)));

export function branches(root: TreeNode): string[] {
  return root.children.length ? [keyOf(root.path), ...root.children.flatMap(branches)] : [];
}
