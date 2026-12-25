import { afterEach, describe, expect, it, vi } from "vitest";
import { cancelled, getPasskey, makePasskey, passkeysSupported } from "./passkeys";

const buf = (...n: number[]) => new Uint8Array(n).buffer;

afterEach(() => {
  Reflect.deleteProperty(navigator, "credentials");
  Reflect.deleteProperty(window, "PublicKeyCredential");
});

describe("passkeys in the browser", () => {
  it("is supported only with the API", () => {
    expect(passkeysSupported()).toBe(false);
    Object.defineProperty(window, "PublicKeyCredential", {
      value: function () {},
      configurable: true,
    });
    Object.defineProperty(navigator, "credentials", { value: {}, configurable: true });
    expect(passkeysSupported()).toBe(true);
  });

  it("turns the server's options into bytes and the answer into base64url", async () => {
    const get = vi.fn().mockResolvedValue({
      id: "AQI",
      rawId: buf(1, 2),
      type: "public-key",
      response: {
        clientDataJSON: buf(251, 255),
        authenticatorData: buf(3),
        signature: buf(4),
        userHandle: null,
      },
      getClientExtensionResults: () => ({}),
    });
    Object.defineProperty(navigator, "credentials", { value: { get }, configurable: true });
    const out = await getPasskey({ challenge: "-_8", rpId: "x.test" });
    const sent = get.mock.calls[0][0].publicKey;
    expect(new Uint8Array(sent.challenge)).toEqual(new Uint8Array([251, 255]));
    expect(out.rawId).toBe("AQI");
    expect(out.response.clientDataJSON).toBe("-_8");
    expect(out.response.userHandle).toBeNull();
  });

  it("a cancelled sheet is not an error to show", async () => {
    const create = vi.fn().mockRejectedValue(new DOMException("x", "NotAllowedError"));
    Object.defineProperty(navigator, "credentials", { value: { create }, configurable: true });
    const err = await makePasskey({
      challenge: "AA",
      user: { id: "AA", name: "a", displayName: "a" },
    }).catch((e) => e);
    expect(cancelled(err)).toBe(true);
    expect(cancelled(new Error("net"))).toBe(false);
  });
});
