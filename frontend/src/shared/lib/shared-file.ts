import {
  SHARE_DB,
  SHARE_KEY,
  SHARE_STORE,
  SHARE_TTL_MS,
  type ShareProblem,
} from "../../../sw/policy.js";

/**
 * A PDF statement sent to the installed app with «Поделиться» (Android, desktop Chrome). The service worker keeps it
 * in IndexedDB (sw/sw.js); the app takes it once after sign-in and hands it to the usual import with a preview.
 * The record is removed as soon as the file is in memory, after 15 minutes unseen, and on sign-out.
 */

export type SharedRecord = { blob: Blob; name?: string; type?: string; at: number };
export type ShareStore = {
  get(): Promise<SharedRecord | undefined>;
  remove(): Promise<void>;
};

const fresh = (r: SharedRecord, now: number) => now >= r.at && now - r.at <= SHARE_TTL_MS;

/** The shared file, removed from the store at once; an old record is removed and not shown. */
export async function takeSharedFile(
  store: ShareStore = deviceStore,
  now = Date.now(),
): Promise<File | null> {
  const record = await store.get().catch(() => undefined);
  if (!record) return null;
  await store.remove().catch(() => undefined);
  if (!fresh(record, now) || !(record.blob instanceof Blob)) return null;
  return new File([record.blob], record.name || "statement.pdf", {
    type: record.type || "application/pdf",
  });
}

/** true while a fresh file waits for sign-in; an old one is removed. */
export async function hasSharedFile(store: ShareStore = deviceStore, now = Date.now()) {
  const record = await store.get().catch(() => undefined);
  if (!record) return false;
  if (fresh(record, now)) return true;
  await store.remove().catch(() => undefined);
  return false;
}

/** Sign-out, an observer, work in someone else's account: the file is dropped unseen. */
export function clearSharedFile(store: ShareStore = deviceStore) {
  return store.remove().catch(() => undefined);
}

/** The reason in the address (?share_error=) when the worker did not take the file. */
export function shareProblemOf(value: string | null): ShareProblem | null {
  return value === "type" || value === "size" || value === "none" ? value : null;
}

function withStore<T>(
  mode: IDBTransactionMode,
  run: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T | undefined> {
  if (typeof indexedDB === "undefined") return Promise.resolve(undefined);
  return new Promise((resolve, reject) => {
    const open = indexedDB.open(SHARE_DB, 1);
    open.onupgradeneeded = () => open.result.createObjectStore(SHARE_STORE);
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result;
      const tx = db.transaction(SHARE_STORE, mode);
      const request = run(tx.objectStore(SHARE_STORE));
      tx.oncomplete = () => {
        db.close();
        resolve(request.result);
      };
      tx.onerror = () => {
        db.close();
        reject(tx.error);
      };
    };
  });
}

/** The record the service worker wrote, in this browser's IndexedDB. */
export const deviceStore: ShareStore = {
  get: () => withStore("readonly", (s) => s.get(SHARE_KEY) as IDBRequest<SharedRecord | undefined>),
  remove: () => withStore("readwrite", (s) => s.delete(SHARE_KEY)).then(() => undefined),
};
