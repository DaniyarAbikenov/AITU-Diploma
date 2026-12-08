import { ApiError, http } from "./client";
import { getToken } from "@/lib/auth";
import type { User } from "./types";

export type Role = "admin" | "operator" | "user" | "observer";
export interface StaffUser {
  id: number;
  email: string;
  name: string;
  role: Role;
  isActive: boolean;
  createdAt: string;
  consentAt: string | null;
  lastSeenAt: string | null;
  operations: number;
}
export interface UserCard {
  user: StaffUser;
  accounts: {
    id: number;
    bank: string;
    name: string;
    kind: string | null;
    currency: string;
    numberMask: string | null;
    confirmed: boolean;
    operations: number;
  }[];
  imports: {
    at: string;
    bank: string;
    source: string;
    status: string;
    parsed: number;
    needsReview: number;
  }[];
  failedImports: string[];
  sessions: number;
}
export interface ImportsOverview {
  banks: { bank: string; done: number; needsReview: number; lastAt: string }[];
  failures: { at: string; userId: number | null; email: string | null; detail: string | null }[];
}
export interface Alert {
  kind: string;
  userId: number | null;
  email: string | null;
  count: number;
  lastAt: string;
}
export interface HealthItem {
  key: string;
  ok: boolean | null;
  value: string | null;
  at: string | null;
}
export interface AuditFilter {
  user?: string;
  action?: string;
  date_from?: string;
  date_to?: string;
}
export interface SysVar {
  key: string;
  category: string;
  titleRu: string;
  unit: string | null;
  value: unknown;
  version: number;
  updatedAt: string;
}
export interface SysVarVersion {
  version: number;
  value: unknown;
  note: string | null;
  changedAt: string;
  changedBy: number | null;
}
export interface ScenarioRow {
  id: string;
  kind: string;
  category: string;
  titleRu: string;
  active: boolean;
  version: number;
  updatedAt: string;
}
export interface Issue {
  path: string;
  message: string;
}
export interface ScenarioReport {
  total: number;
  valid: number;
  ok: boolean;
  fileError?: string;
  items: {
    index: number;
    id: string | null;
    errors: Issue[];
    warnings: Issue[];
    isNew: boolean | null;
  }[];
  saved?: boolean;
  created?: number;
  updated?: number;
}
export interface AuditRow {
  id: number;
  at: string;
  actorId: number | null;
  actorRole: string;
  actorEmail: string | null;
  action: string;
  subjectId: number | null;
  subjectEmail: string | null;
  impersonatorId: number | null;
  impersonatorEmail: string | null;
  detail: string | null;
}
export interface Share {
  id: number;
  accountId: number;
  accountName: string;
  observerEmail: string;
  createdAt: string;
}
export interface SharedAccount {
  shareId: number;
  ownerName: string;
  account: { id: string; bank: string; name: string; currency: string; balance: number };
}
export interface SharedTx {
  id: string;
  date: string;
  amount: number;
  currency: string;
  merchant: string;
}

const json = (method: string, b: unknown): RequestInit => ({ method, body: JSON.stringify(b) });
const file = (f: File): RequestInit => {
  const form = new FormData();
  form.append("file", f);
  return { method: "POST", body: form };
};

const query = (o: object) => {
  const p = new URLSearchParams(Object.entries(o).filter(([, v]) => v));
  return p.size ? `?${p}` : "";
};

export const adminApi = {
  users: (q = "") => http<StaffUser[]>("/admin/users" + (q ? `?q=${encodeURIComponent(q)}` : "")),
  patchUser: (id: number, p: { role?: Role; isActive?: boolean }) =>
    http<StaffUser>(`/admin/users/${id}`, json("PATCH", p)),
  audit: (f: AuditFilter = {}) => http<AuditRow[]>("/admin/audit" + query({ ...f, limit: 300 })),
  auditActions: () => http<string[]>("/admin/audit/actions"),
  /** CSV, not JSON: fetched with the token and handed to the browser as a file. */
  exportAudit: async (f: AuditFilter) => {
    const base = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api/v1";
    const res = await fetch(base + "/admin/audit/export" + query(f), {
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    if (!res.ok) throw new ApiError(res.status, "Не удалось выгрузить журнал");
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = "audit.csv";
    a.click();
    URL.revokeObjectURL(url);
  },
  userCard: (id: number) => http<UserCard>(`/admin/users/${id}`),
  setPassword: (id: number, password?: string) =>
    http<{ temporary: string | null }>(
      `/admin/users/${id}/password`,
      json("POST", password ? { password } : {}),
    ),
  endSessions: (id: number) => http(`/admin/users/${id}/logout`, { method: "POST" }),
  impersonate: (id: number) =>
    http<{ token: string; user: User; onboarded: boolean }>(`/admin/users/${id}/impersonate`, {
      method: "POST",
    }),
  eraseData: (id: number, email: string) =>
    http(`/admin/users/${id}/erase`, json("POST", { email })),
  imports: () => http<ImportsOverview>("/admin/imports"),
  alerts: () => http<Alert[]>("/admin/alerts"),
  health: () => http<HealthItem[]>("/admin/health"),
  variables: () => http<SysVar[]>("/system/variables"),
  variableVersions: (key: string) =>
    http<SysVarVersion[]>(`/system/variables/${encodeURIComponent(key)}/versions`),
  setVariable: (
    key: string,
    b: { value: unknown; category?: string; titleRu?: string; unit?: string; note?: string },
  ) => http<SysVar>(`/admin/variables/${encodeURIComponent(key)}`, json("PUT", b)),
  scenarios: () => http<ScenarioRow[]>("/system/scenarios?all=1"),
  validateScenarios: (f: File) => http<ScenarioReport>("/admin/scenarios/validate", file(f)),
  importScenarios: (f: File, skipInvalid: boolean) =>
    http<ScenarioReport>(`/admin/scenarios/import?skip_invalid=${skipInvalid ? 1 : 0}`, file(f)),
  setScenarioActive: (id: string, active: boolean) =>
    http<ScenarioRow>(`/admin/scenarios/${encodeURIComponent(id)}`, json("PATCH", { active })),
  shares: () => http<Share[]>("/shares"),
  share: (accountId: number, observerEmail: string) =>
    http<Share>("/shares", json("POST", { accountId, observerEmail })),
  revoke: (id: number) => http<{ ok: boolean }>(`/shares/${id}`, { method: "DELETE" }),
  sharedAccounts: () => http<SharedAccount[]>("/shared/accounts"),
  sharedTransactions: (accountId: string) =>
    http<SharedTx[]>(`/shared/accounts/${accountId}/transactions?limit=200`),
};
