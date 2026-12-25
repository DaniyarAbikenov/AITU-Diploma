// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, ApiError } from "@/shared/api/client";
import { DataTransfer } from "./DataTransfer";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const counts = { accounts: 3, transactions: 120, payments: 7, goals: 2, other: 11, skipped: 0 };
const file = (text: string) => new File([text], "zapas-export.json", { type: "application/json" });
const choose = (f: File) =>
  fireEvent.change(screen.getByLabelText("Загрузить из файла", { selector: "input" }), {
    target: { files: [f] },
  });
const mount = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <DataTransfer />
    </QueryClientProvider>,
  );

describe("loading an export into this account", () => {
  it("shows the figures of the file first and loads only after the confirmation", async () => {
    const preview = vi.spyOn(api, "previewMyImport").mockResolvedValue(counts);
    const load = vi.spyOn(api, "importMyData").mockResolvedValue(counts);
    mount();
    choose(file('{"format":"zapas-export-1","tables":{}}'));
    expect(await screen.findByText("Операции: 120")).toBeInTheDocument();
    expect(screen.getByText("Счета: 3")).toBeInTheDocument();
    expect(preview).toHaveBeenCalledWith({ format: "zapas-export-1", tables: {} });
    expect(load).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Загрузить" }));
    expect(await screen.findByRole("region", { name: "Загружено" })).toBeInTheDocument();
    expect(load).toHaveBeenCalledWith({ format: "zapas-export-1", tables: {} });
  });

  it("leaves everything alone when the person cancels", async () => {
    vi.spyOn(api, "previewMyImport").mockResolvedValue(counts);
    const load = vi.spyOn(api, "importMyData");
    mount();
    choose(file("{}"));
    fireEvent.click(await screen.findByRole("button", { name: "Отмена" }));
    expect(screen.queryByText("Операции: 120")).toBeNull();
    expect(load).not.toHaveBeenCalled();
  });

  it("says what the server refused with, for an account that is not empty", async () => {
    vi.spyOn(api, "previewMyImport").mockRejectedValue(
      new ApiError(
        409,
        "В этом аккаунте уже есть счета или операции. Загрузить файл можно только в пустой аккаунт.",
      ),
    );
    mount();
    choose(file("{}"));
    expect(await screen.findByRole("alert")).toHaveTextContent("только в пустой аккаунт");
    expect(screen.queryByRole("button", { name: "Загрузить" })).toBeNull();
  });

  it("does not send a file that is not JSON", async () => {
    const preview = vi.spyOn(api, "previewMyImport");
    mount();
    choose(file("это не json"));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Файл не читается"));
    expect(preview).not.toHaveBeenCalled();
  });
});
