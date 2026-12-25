import { describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";
import { useTelegramBack } from "./telegram";

function Probe({ back }: { back: (() => void) | null }) {
  useTelegramBack(back);
  return null;
}

describe("useTelegramBack", () => {
  it("shows Telegram's back arrow while there is somewhere to go and hides it after", () => {
    const BackButton = { show: vi.fn(), hide: vi.fn(), onClick: vi.fn(), offClick: vi.fn() };
    window.Telegram = { WebApp: { BackButton } } as never;
    const back = vi.fn();
    const { unmount } = render(<Probe back={back} />);
    expect(BackButton.onClick).toHaveBeenCalledWith(back);
    expect(BackButton.show).toHaveBeenCalled();
    unmount();
    expect(BackButton.offClick).toHaveBeenCalledWith(back);
    expect(BackButton.hide).toHaveBeenCalled();
    window.Telegram = undefined;
  });
  it("does nothing outside Telegram or without a target", () => {
    expect(() => render(<Probe back={vi.fn()} />)).not.toThrow();
    const BackButton = { show: vi.fn(), hide: vi.fn(), onClick: vi.fn(), offClick: vi.fn() };
    window.Telegram = { WebApp: { BackButton } } as never;
    render(<Probe back={null} />);
    expect(BackButton.show).not.toHaveBeenCalled();
    window.Telegram = undefined;
  });
});
