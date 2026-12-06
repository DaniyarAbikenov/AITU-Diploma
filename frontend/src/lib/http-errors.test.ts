import { describe, expect, it } from "vitest";
import {
  MAX_UPLOAD_MB,
  networkMessage,
  retryAfterText,
  statusMessage,
  uploadSizeError,
} from "./http-errors";

describe("upload size", () => {
  it("lets a 310 KB statement through and stops an 11 MB one before sending", () => {
    expect(uploadSizeError({ size: 310 * 1024 })).toBeNull();
    expect(uploadSizeError({ size: MAX_UPLOAD_MB * 1024 * 1024 })).toBeNull();
    expect(uploadSizeError({ size: 11 * 1024 * 1024 })).toContain("максимум 10 МБ");
  });
});

describe("network failures", () => {
  it("never shows «Failed to fetch»", () => {
    const m = networkMessage(new TypeError("Failed to fetch"), true);
    expect(m).not.toContain("Failed to fetch");
    expect(m).toContain("по частям");
  });
  it("tells a timeout from a broken connection", () => {
    expect(networkMessage(new DOMException("x", "TimeoutError"), true)).toContain(
      "слишком долго разбирает",
    );
    expect(networkMessage(new TypeError("Failed to fetch"), false)).toContain("Нет связи");
  });
});

describe("answers", () => {
  it("names the wait for the rate limit", () => {
    expect(retryAfterText(0)).toBe("позже");
    expect(retryAfterText(30)).toBe("минуту");
    expect(retryAfterText(600)).toBe("10 мин.");
    expect(statusMessage(429, "x", 540)).toContain("9 мин.");
  });
  it("keeps the server's own reason and explains proxy errors without a body", () => {
    expect(statusMessage(422, "Файл не читается", 0)).toBe("Файл не читается");
    expect(statusMessage(413, "Файл больше 10 МБ", 0)).toBe("Файл больше 10 МБ");
    expect(statusMessage(413, undefined, 0)).toContain("10 МБ");
    expect(statusMessage(502, undefined, 0)).toContain("перезапускается");
    expect(statusMessage(500, undefined, 0)).toContain("на сервере");
  });
});
