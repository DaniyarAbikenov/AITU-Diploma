import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { User } from "@/shared/api/types";
import { useSession } from "@/shared/lib/auth";

/** Kept in the browser too: without a connection the tour must not come back before the server hears about it. */
export const tourKey = (userId: string) => `navigator.tourDone.${userId}`;

const seenHere = (id: string) => {
  try {
    return localStorage.getItem(tourKey(id)) !== null;
  } catch {
    return false;
  }
};

/**
 * Whether the tour is on the screen. It starts by itself once, for a person the server has not recorded it for, and
 * never for an administrator working in someone's account.
 */
export function useTour(me: User | undefined, ready: boolean) {
  const qc = useQueryClient();
  const impersonating = !!useSession()?.back;
  const [open, setOpen] = useState(false);
  const checked = useRef<string | null>(null);
  const save = useCallback(
    (id: string) => {
      try {
        localStorage.setItem(tourKey(id), "1");
      } catch {
        // private mode: the server's record is enough
      }
      api
        .updateMe({ tourDone: true })
        .then((u) => qc.setQueryData(["me"], u))
        .catch(() => undefined); // offline: sent again on the next visit
    },
    [qc],
  );
  useEffect(() => {
    if (!ready || !me || impersonating || checked.current === me.id) return;
    checked.current = me.id;
    if (me.tourDone !== false) return;
    if (seenHere(me.id)) save(me.id);
    else setOpen(true);
  }, [ready, me, impersonating, save]);
  const start = useCallback(() => setOpen(true), []);
  const close = useCallback(() => {
    setOpen(false);
    if (me && !impersonating && me.tourDone !== true) save(me.id);
  }, [me, impersonating, save]);
  return { open, start, close };
}
