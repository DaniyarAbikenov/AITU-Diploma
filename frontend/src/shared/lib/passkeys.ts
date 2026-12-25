/** The browser's side of a passkey (WebAuthn): the server's JSON options go in, the answer comes out as JSON. */
const bytes = (s: string): ArrayBuffer => {
  const b64 = s
    .replace(/-/g, "+")
    .replace(/_/g, "/")
    .padEnd(Math.ceil(s.length / 4) * 4, "=");
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
};
const text = (b: ArrayBuffer | null | undefined): string | null => {
  if (!b) return null;
  let bin = "";
  for (const x of new Uint8Array(b)) bin += String.fromCharCode(x);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};

type Desc = { id: string; type: "public-key"; transports?: AuthenticatorTransport[] };
const descriptors = (list: Desc[] | undefined) =>
  (list ?? []).map((c) => ({ ...c, id: bytes(c.id) }));

/** The device can make and use passkeys. */
export const passkeysSupported = () =>
  typeof window !== "undefined" &&
  typeof window.PublicKeyCredential === "function" &&
  !!navigator.credentials;

/** The person cancelled the system sheet (or it timed out): not an error to show. */
export const cancelled = (e: unknown) =>
  e instanceof DOMException && (e.name === "NotAllowedError" || e.name === "AbortError");

export type Options = Record<string, unknown>;

export async function makePasskey(options: Options) {
  const o = options as unknown as {
    challenge: string;
    user: { id: string; name: string; displayName: string };
    excludeCredentials?: Desc[];
  } & PublicKeyCredentialCreationOptions;
  const cred = (await navigator.credentials.create({
    publicKey: {
      ...o,
      challenge: bytes(o.challenge),
      user: { ...o.user, id: bytes(o.user.id) },
      excludeCredentials: descriptors(o.excludeCredentials),
    },
  })) as PublicKeyCredential | null;
  if (!cred) throw new DOMException("cancelled", "NotAllowedError");
  const r = cred.response as AuthenticatorAttestationResponse;
  return {
    id: cred.id,
    rawId: text(cred.rawId),
    type: cred.type,
    response: {
      clientDataJSON: text(r.clientDataJSON),
      attestationObject: text(r.attestationObject),
      transports: r.getTransports?.() ?? [],
    },
    clientExtensionResults: cred.getClientExtensionResults(),
  };
}

export async function getPasskey(options: Options) {
  const o = options as unknown as {
    challenge: string;
    allowCredentials?: Desc[];
  } & PublicKeyCredentialRequestOptions;
  const cred = (await navigator.credentials.get({
    publicKey: {
      ...o,
      challenge: bytes(o.challenge),
      allowCredentials: descriptors(o.allowCredentials),
    },
  })) as PublicKeyCredential | null;
  if (!cred) throw new DOMException("cancelled", "NotAllowedError");
  const r = cred.response as AuthenticatorAssertionResponse;
  return {
    id: cred.id,
    rawId: text(cred.rawId),
    type: cred.type,
    response: {
      clientDataJSON: text(r.clientDataJSON),
      authenticatorData: text(r.authenticatorData),
      signature: text(r.signature),
      userHandle: text(r.userHandle),
    },
    clientExtensionResults: cred.getClientExtensionResults(),
  };
}
