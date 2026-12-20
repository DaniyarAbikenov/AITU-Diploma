import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { askConfirm, ConfirmHost } from "./confirm-dialog";

describe("askConfirm", () => {
  it("asks in the app's own window, not the browser's", async () => {
    const native = vi.spyOn(window, "confirm");
    render(<ConfirmHost />);
    let answer: Promise<boolean> = Promise.resolve(false);
    act(() => {
      answer = askConfirm("Удалить счёт?");
    });
    const box = await screen.findByRole("dialog", { name: "Подтвердите действие" });
    expect(box).toHaveTextContent("Удалить счёт?");
    expect(screen.getByRole("button", { name: "Отмена" })).toHaveFocus();
    fireEvent.click(screen.getByRole("button", { name: "Да" }));
    await expect(answer).resolves.toBe(true);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(native).not.toHaveBeenCalled();
  });

  it("answers no on Cancel and on Escape", async () => {
    render(<ConfirmHost />);
    let answer: Promise<boolean> = Promise.resolve(true);
    act(() => {
      answer = askConfirm("Выйти?");
    });
    fireEvent.click(await screen.findByRole("button", { name: "Отмена" }));
    await expect(answer).resolves.toBe(false);
    act(() => {
      answer = askConfirm("Выйти?");
    });
    fireEvent.keyDown(await screen.findByRole("dialog"), { key: "Escape" });
    await expect(answer).resolves.toBe(false);
  });
});
