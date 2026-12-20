/** Asking for reminders: only on a press of the button that starts a challenge, never on its own. */
import { api } from "@/shared/api/client";

export type Reminders = "on" | "denied" | "unsupported" | "off";

const bytes = (key: string) => {
  const raw = atob(
    key.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (key.length % 4)) % 4),
  );
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
};

/** `key` is the server's public key, null while reminders are not set up there ("off": nothing to say). */
export async function enableReminders(key: string | null | undefined): Promise<Reminders> {
  if (!key) return "off";
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window))
    return "unsupported";
  // first, while the press still counts as the person's gesture
  if ((await Notification.requestPermission()) !== "granted") return "denied";
  try {
    const worker = await navigator.serviceWorker.getRegistration();
    if (!worker) return "unsupported";
    const subscription =
      (await worker.pushManager.getSubscription()) ??
      (await worker.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: bytes(key),
      }));
    await api.subscribePush(subscription.endpoint);
    return "on";
  } catch {
    return "unsupported";
  }
}
