/** The support chat (the widget in the corner) and the administrator's CRM: dashboard, conversations, saved context of
    failed imports. Written by hand like admin.ts: these routes stay in v1. */
import { API_BASE } from "@/shared/lib/env";
import { http } from "./http";

export interface SupportMessage {
  id: number;
  role: "user" | "bot" | "staff";
  text: string;
  at: string;
}
export interface Suggestion {
  key: string;
  title: string;
}
export interface SupportState {
  token: string;
  status: string;
  messages: SupportMessage[];
  suggestions: Suggestion[];
  askEmail: boolean;
  emailGuess?: string | null;
  canFinish: boolean;
  sent: boolean;
  followUp: boolean;
}
export type SupportSay = {
  token?: string | null;
  text?: string;
  action?: "other" | "helped" | "not_helped" | "done";
  faq?: string;
  page?: string;
};

const json = (method: string, b: unknown): RequestInit => ({ method, body: JSON.stringify(b) });

export const supportApi = {
  say: (b: SupportSay) => http<SupportState>("/support/say", json("POST", b)),
  thread: (token: string) =>
    http<SupportState>(`/support/thread?token=${encodeURIComponent(token)}`),
};

export interface SupportRow {
  id: number;
  status: string;
  email: string | null;
  userId: number | null;
  userEmail: string | null;
  page: string | null;
  createdAt: string;
  updatedAt: string;
  unread: number;
  messages: number;
  preview: string;
}
export interface SupportDetail {
  thread: SupportRow;
  messages: SupportMessage[];
}
export interface Point {
  day: string;
  value: number;
}
export interface Dashboard {
  at: string;
  users: { total: number; active: number; blocked: number; deleted: number; withData: number };
  newUsers: { today: number; week: number; month: number };
  online: number;
  activeNow: number;
  dau: number;
  wau: number;
  mau: number;
  logins24h: number;
  logouts24h: number;
  failedLogins24h: number;
  operations: { total: number; loaded24h: number; loaded7d: number };
  imports: { done7d: number; failed7d: number; needReview7d: number };
  support: { waiting: number; chatting: number; total7d: number };
  problems: { open: number; withFile: number };
  errors24h: number;
  signups: Point[];
  /** sign-ups of the last 30 days by the label of the link (null: without one) */
  sources: { source: string | null; people: number; withData: number }[];
  logins: Point[];
  loaded: Point[];
  hourly: Point[];
}
export interface Anomaly {
  kind: string;
  severity: "info" | "warn" | "high";
  userId: number | null;
  email: string | null;
  count: number;
  lastAt: string | null;
}
export interface Problem {
  id: number;
  at: string;
  userId: number | null;
  email: string | null;
  kind: string;
  status: number | null;
  reason: string | null;
  bank: string | null;
  requestId: string | null;
  fileName: string | null;
  fileSize: number | null;
  fileSha256: string | null;
  hasFile: boolean;
  purged: boolean;
  context: Record<string, unknown> | null;
  note: string | null;
  resolved: boolean;
}

export const crmApi = {
  threads: (status = "") =>
    http<SupportRow[]>("/admin/support" + (status ? `?status=${status}` : "")),
  thread: (id: number) => http<SupportDetail>(`/admin/support/${id}`),
  reply: (id: number, text: string) =>
    http<SupportDetail>(`/admin/support/${id}/reply`, json("POST", { text })),
  setStatus: (id: number, status: "open" | "closed") =>
    http<{ ok: boolean }>(`/admin/support/${id}`, json("PATCH", { status })),
  dashboard: () => http<Dashboard>("/admin/dashboard"),
  anomalies: () => http<Anomaly[]>("/admin/anomalies"),
  problems: (resolved = false) => http<Problem[]>(`/admin/problems?resolved=${resolved}`),
  patchProblem: (id: number, b: { note?: string; resolved?: boolean }) =>
    http<Problem>(`/admin/problems/${id}`, json("PATCH", b)),
  /** The file is fetched with the sign-in and handed to the browser; the link itself needs no token. */
  problemFile: async (id: number, name: string) => {
    const res = await fetch(`${API_BASE}/admin/problems/${id}/file`, { credentials: "include" });
    if (!res.ok) throw new Error(String(res.status));
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    a.click();
    URL.revokeObjectURL(url);
  },
  deleteUser: (id: number) => http<{ ok: boolean }>(`/admin/users/${id}/delete`, json("POST", {})),
  restoreUser: (id: number) =>
    http<{ ok: boolean }>(`/admin/users/${id}/restore`, json("POST", {})),
  deletedUsers: () => http<import("./admin").StaffUser[]>("/admin/users?deleted=true"),
};
