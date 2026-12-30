import { beforeEach, expect, it } from "vitest";
import { cameFrom, labelOf, rememberCameFrom } from "./came-from";

const DAY = 86_400_000;
beforeEach(() => localStorage.clear());

it("reads only a short label", () => {
  expect(labelOf("?src=Instagram")).toBe("instagram");
  expect(labelOf("?utm_source=tiktok&lang=kk")).toBe("tiktok");
  expect(labelOf("?src=https://x.kz")).toBeNull();
  expect(labelOf("?src=")).toBeNull();
  expect(labelOf("")).toBeNull();
});

it("keeps the first link for 30 days", () => {
  rememberCameFrom("?src=instagram", 0);
  rememberCameFrom("?src=chat1", DAY);
  expect(cameFrom(2 * DAY)).toEqual({ cameFrom: "instagram" });
  expect(cameFrom(31 * DAY)).toEqual({});
  rememberCameFrom("?src=chat1", 31 * DAY);
  expect(cameFrom(31 * DAY)).toEqual({ cameFrom: "chat1" });
});

it("survives a broken record", () => {
  localStorage.setItem("nav.came-from", "{oops");
  expect(cameFrom()).toEqual({});
});
