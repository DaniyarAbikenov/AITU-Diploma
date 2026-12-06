import { http } from "./client";

export type Role = "admin" | "operator" | "user" | "observer";
export interface StaffUser {
  id: number;
  email: string;
  name: string;
  role: Role;
  isActive: boolean;
  createdAt: string;
  consentAt: string | null;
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
  action: string;
  subjectId: number | null;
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

export const adminApi = {
  users: (q = "") => http<StaffUser[]>("/admin/users" + (q ? `?q=${encodeURIComponent(q)}` : "")),
  patchUser: (id: number, p: { role?: Role; isActive?: boolean }) =>
    http<StaffUser>(`/admin/users/${id}`, json("PATCH", p)),
  audit: () => http<AuditRow[]>("/admin/audit?limit=300"),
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
