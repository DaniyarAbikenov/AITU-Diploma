// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { supportApi, type SupportState } from "@/shared/api/support";
import { SupportWidget } from "./SupportWidget";

vi.mock("@tanstack/react-router", () => ({
  useRouterState: ({ select }: { select: (s: { location: { pathname: string } }) => string }) =>
    select({ location: { pathname: "/navigator/operations" } }),
}));

const state = (over: Partial<SupportState>): SupportState => ({
  token: "tok",
  status: "chatting",
  messages: [],
  suggestions: [],
  askEmail: false,
  canFinish: false,
  sent: false,
  followUp: false,
  ...over,
});
const bot = (id: number, text: string) => ({
  id,
  role: "bot" as const,
  text,
  at: "2026-12-26T05:00:00Z",
});
const me = (id: number, text: string) => ({
  id,
  role: "user" as const,
  text,
  at: "2026-12-26T05:00:00Z",
});

beforeEach(() => localStorage.clear());
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("the support chat in the corner", () => {
  it("is a button first; opening it starts with the one-line greeting and the list of questions", async () => {
    const say = vi.spyOn(supportApi, "say").mockResolvedValue(
      state({
        messages: [bot(1, "Здравствуйте, опишите, что случилось.")],
        suggestions: [
          { key: "upload", title: "Как загрузить выписку" },
          { key: "other", title: "Другое" },
        ],
      }),
    );
    render(<SupportWidget />);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Написать в поддержку" }));
    expect(await screen.findByText("Здравствуйте, опишите, что случилось.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Как загрузить выписку" })).toBeInTheDocument();
    expect(say).toHaveBeenCalledWith(expect.objectContaining({ page: "/navigator/operations" }));
    expect(localStorage.getItem("support_token")).toBe("tok");
  });

  it("a question button sends its key and shows the ready answer with the helped buttons", async () => {
    const say = vi
      .spyOn(supportApi, "say")
      .mockResolvedValueOnce(
        state({
          messages: [bot(1, "Здравствуйте, опишите, что случилось.")],
          suggestions: [{ key: "upload", title: "Как загрузить выписку" }],
        }),
      )
      .mockResolvedValueOnce(
        state({
          messages: [
            bot(1, "Здравствуйте, опишите, что случилось."),
            me(2, "Как загрузить выписку"),
            bot(3, "Откройте «Операции» и нажмите «Загрузить выписку»."),
          ],
          followUp: true,
        }),
      );
    render(<SupportWidget />);
    fireEvent.click(screen.getByRole("button", { name: "Написать в поддержку" }));
    fireEvent.click(await screen.findByRole("button", { name: "Как загрузить выписку" }));
    expect(await screen.findByText(/Откройте «Операции»/)).toBeInTheDocument();
    expect(say).toHaveBeenLastCalledWith(expect.objectContaining({ faq: "upload", token: "tok" }));
    expect(screen.getByRole("button", { name: "Помогло" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Это всё" })).toBeInTheDocument();
  });

  it("asks for the e-mail with an e-mail field after the person says that is all", async () => {
    vi.spyOn(supportApi, "say")
      .mockResolvedValueOnce(
        state({ messages: [bot(1, "Здравствуйте, опишите, что случилось.")], canFinish: true }),
      )
      .mockResolvedValueOnce(
        state({
          messages: [
            bot(1, "Привет"),
            bot(2, "Спасибо. Напишите ваш email, и мы ответим вам, как только разберёмся."),
          ],
          askEmail: true,
          emailGuess: "dana@example.com",
        }),
      );
    render(<SupportWidget />);
    fireEvent.click(screen.getByRole("button", { name: "Написать в поддержку" }));
    fireEvent.click(await screen.findByRole("button", { name: "Это всё" }));
    const field = await screen.findByPlaceholderText("name@example.com");
    expect(field).toHaveAttribute("type", "email");
    expect(field).toHaveValue("dana@example.com");
  });

  it("takes an old conversation back from the saved token", async () => {
    localStorage.setItem("support_token", "old");
    const thread = vi
      .spyOn(supportApi, "thread")
      .mockResolvedValue(state({ token: "old", messages: [bot(1, "Ответ от поддержки")] }));
    render(<SupportWidget />);
    fireEvent.click(screen.getByRole("button", { name: "Написать в поддержку" }));
    expect(await screen.findByText("Ответ от поддержки")).toBeInTheDocument();
    expect(thread).toHaveBeenCalledWith("old");
  });
});
