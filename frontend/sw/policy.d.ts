// Types of sw/policy.js for the tests (the worker itself is plain JavaScript).
type RequestLike = { url: string; method: string; mode?: string; headers?: { has(name: string): boolean } };
export const PRECACHE: string[];
export const ASSETS_MAX: number;
export const CACHE_PREFIX: string;
export function isServerPath(pathname: string): boolean;
export function routeOf(request: RequestLike, origin: string): "share" | "navigate" | "asset" | null;
export function storable(response: { status: number; type: string } | null | undefined): boolean;
export function staleCaches(names: string[], keep: string[]): string[];
