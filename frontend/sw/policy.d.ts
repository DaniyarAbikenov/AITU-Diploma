// Types of sw/policy.js for the tests (the worker itself is plain JavaScript).
type RequestLike = {
  url: string;
  method: string;
  mode?: string;
  headers?: { has(name: string): boolean };
};
export const PRECACHE: string[];
export const ASSETS_MAX: number;
export const CACHE_PREFIX: string;
export function isServerPath(pathname: string): boolean;
export function routeOf(
  request: RequestLike,
  origin: string,
): "share" | "navigate" | "asset" | null;
export function storable(response: { status: number; type: string } | null | undefined): boolean;
export function staleCaches(names: string[], keep: string[]): string[];
export const SHARE_DB: string;
export const SHARE_STORE: string;
export const SHARE_KEY: string;
export const SHARE_MAX_BYTES: number;
export const SHARE_TTL_MS: number;
export type ShareProblem = "none" | "type" | "size";
export function shareProblem(
  file: { size: number; name?: string; type?: string } | string | null | undefined,
  head?: Uint8Array | number[] | null,
): ShareProblem | null;
export function shareRedirect(problem: ShareProblem | null): string;
