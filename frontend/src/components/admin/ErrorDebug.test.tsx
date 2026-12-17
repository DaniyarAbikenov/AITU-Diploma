import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import { FormError } from "@/components/navigator/live/forms";

describe("FormError for an administrator", () => {
  it("shows the traceback the server added", () => {
    const err = new ApiError(500, "Что-то пошло не так. Код ошибки: abc.");
    err.debug = {
      id: 7,
      type: "RuntimeError",
      message: "boom",
      route: "/api/v1/x",
      status: 500,
      stack: "File a.py, line 1",
    };
    render(<FormError error={err} />);
    expect(screen.getByRole("alert").textContent).toContain("Код ошибки: abc");
    expect(screen.getByText(/RuntimeError · \/api\/v1\/x · #7/)).toBeTruthy();
    expect(screen.getByText("File a.py, line 1")).toBeTruthy();
  });

  it("shows a person only the short text", () => {
    render(<FormError error={new ApiError(500, "Что-то пошло не так. Код ошибки: abc.")} />);
    expect(screen.queryByText(/RuntimeError/)).toBeNull();
    expect(screen.queryByRole("group")).toBeNull();
  });
});
