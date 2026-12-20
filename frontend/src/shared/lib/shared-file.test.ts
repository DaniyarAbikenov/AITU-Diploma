import { describe, expect, it } from "vitest";
import { SHARE_MAX_BYTES, SHARE_TTL_MS, shareProblem, shareRedirect } from "../../../sw/policy.js";
import {
  clearSharedFile,
  hasSharedFile,
  shareProblemOf,
  takeSharedFile,
  type SharedRecord,
  type ShareStore,
} from "./shared-file";

const PDF = [0x25, 0x50, 0x44, 0x46, 0x2d]; // %PDF-
const NOW = Date.parse("2026-12-08T12:00:00Z");

function memory(record?: SharedRecord): ShareStore & { record?: SharedRecord } {
  const store = {
    record,
    get: async () => store.record,
    remove: async () => void (store.record = undefined),
  };
  return store;
}
const pdf = (at = NOW) => ({
  blob: new Blob(["%PDF-1.4 synthetic"], { type: "application/pdf" }),
  name: "kaspi.pdf",
  type: "application/pdf",
  at,
});

describe("a statement shared from another app: what the worker takes", () => {
  it("takes a PDF up to 10 MB", () => {
    expect(shareProblem({ name: "Выписка.PDF", type: "", size: 1000 }, PDF)).toBeNull();
    expect(
      shareProblem({ name: "x", type: "application/pdf", size: SHARE_MAX_BYTES }, PDF),
    ).toBeNull();
  });
  it("refuses another type, a file named .pdf that is not one, a big or an empty file", () => {
    expect(
      shareProblem(
        { name: "list.csv", type: "text/csv", size: 10 },
        [0x61, 0x2c, 0x62, 0x0a, 0x31],
      ),
    ).toBe("type");
    expect(
      shareProblem({ name: "fake.pdf", type: "application/pdf", size: 10 }, [0x50, 0x4b, 3, 4, 0]),
    ).toBe("type");
    expect(shareProblem({ name: "photo.jpg", type: "image/jpeg", size: 10 }, PDF)).toBe("type");
    expect(
      shareProblem({ name: "big.pdf", type: "application/pdf", size: SHARE_MAX_BYTES + 1 }, PDF),
    ).toBe("size");
    expect(shareProblem({ name: "empty.pdf", type: "application/pdf", size: 0 }, PDF)).toBe("none");
    expect(shareProblem(null)).toBe("none");
    expect(shareProblem("text")).toBe("none");
  });
  it("opens the operations, with the reason when the file was not taken", () => {
    expect(shareRedirect(null)).toBe("/navigator?tab=transactions&mode=live&shared=1");
    expect(shareRedirect("size")).toBe(
      "/navigator?tab=transactions&mode=live&import=1&share_error=size",
    );
    expect(shareProblemOf("size")).toBe("size");
    expect(shareProblemOf("<script>")).toBeNull();
  });
});

describe("a statement shared from another app: what the app does with it", () => {
  it("takes the file once and empties the store at once", async () => {
    const store = memory(pdf());
    const file = await takeSharedFile(store, NOW + 60_000);
    expect(file?.name).toBe("kaspi.pdf");
    expect(file?.type).toBe("application/pdf");
    expect(store.record).toBeUndefined();
    expect(await takeSharedFile(store, NOW + 60_000)).toBeNull();
  });
  it("drops a file older than 15 minutes without showing it", async () => {
    const store = memory(pdf());
    expect(await hasSharedFile(store, NOW + SHARE_TTL_MS)).toBe(true);
    expect(await hasSharedFile(store, NOW + SHARE_TTL_MS + 1)).toBe(false);
    expect(store.record).toBeUndefined();
    const late = memory(pdf());
    expect(await takeSharedFile(late, NOW + SHARE_TTL_MS + 1)).toBeNull();
    expect(late.record).toBeUndefined();
  });
  it("is cleared on sign-out and for people who may not import", async () => {
    const store = memory(pdf());
    await clearSharedFile(store);
    expect(store.record).toBeUndefined();
    expect(await hasSharedFile(store, NOW)).toBe(false);
  });
  it("works without IndexedDB (an old browser): nothing is waiting", async () => {
    expect(await hasSharedFile()).toBe(false);
    expect(await takeSharedFile()).toBeNull();
  });
});
