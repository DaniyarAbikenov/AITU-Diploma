import { describe, expect, it } from "vitest";
import type { ImportUndo } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { undoLines } from "./import-undo";

const u = (p: Partial<ImportUndo> = {}): ImportUndo => ({
  operations: 12,
  edited: 0,
  linked: 0,
  transfers: 0,
  checkpoint: false,
  removesAccount: false,
  ...p,
});

describe("undoLines", () => {
  it("asks to check the balance after undoing an import made before imports recorded their changes", () => {
    expect(undoLines(u({ legacy: true }))).toContain(ru.imports.legacy);
    expect(undoLines(u({ legacy: false }))).not.toContain(ru.imports.legacy);
  });

  it("names only what the undo touches", () => {
    expect(undoLines(u())).toEqual([ru.imports.removes(12), ru.imports.keeps]);
  });

  it("warns about the person's own changes, links, pairs, the balance and the account", () => {
    const lines = undoLines(
      u({ edited: 2, linked: 1, transfers: 1, checkpoint: true, removesAccount: true }),
    );
    expect(lines).toEqual([
      ru.imports.removes(12),
      ru.imports.edited(2),
      ru.imports.linked(1),
      ru.imports.transfers(1),
      ru.imports.checkpoint,
      ru.imports.removesAccount,
      ru.imports.keeps,
    ]);
  });
});
