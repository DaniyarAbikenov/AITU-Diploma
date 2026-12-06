import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AccountWays } from "./AccountWays";

afterEach(cleanup);
const show = (required: boolean) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AccountWays today="2026-12-06" notify={() => undefined} balanceRequired={required} />
    </QueryClientProvider>,
  );

describe("AccountWays", () => {
  it("makes the balance required in the onboarding form", () => {
    show(true);
    fireEvent.click(screen.getByRole("button", { name: /Добавить вручную/ }));
    expect(screen.getByLabelText("Сумма (в валюте счёта)")).toBeRequired();
  });
  it("leaves the balance optional elsewhere and goes back with «Отмена»", () => {
    show(false);
    fireEvent.click(screen.getByRole("button", { name: /Добавить вручную/ }));
    expect(screen.getByLabelText("Сумма (в валюте счёта)")).not.toBeRequired();
    fireEvent.click(screen.getByRole("button", { name: "Отмена" }));
    expect(screen.getByRole("button", { name: /Загрузить/ })).toBeInTheDocument();
  });
});
