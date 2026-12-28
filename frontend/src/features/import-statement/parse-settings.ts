import { useEffect, useState } from "react";
import { useFeature } from "@/shared/lib/features";
import { localParseAvailable } from "@/shared/lib/local-parse";

const KEY = "nv.parse";

export type ParseSettings = {
  /** Where the statement is read. */
  where: "device" | "server";
  /** Names, ИИН and numbers in transfers are cut before anything is stored or sent. */
  hide: boolean;
  /** When the server cannot read the file either, keep it so the error can be found. */
  keep: boolean;
};
const DEFAULTS: ParseSettings = { where: "device", hide: true, keep: false };

function load(): ParseSettings {
  try {
    return {
      ...DEFAULTS,
      ...(JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<ParseSettings>),
    };
  } catch {
    return DEFAULTS;
  }
}

/** The choice of where a statement is read. `on`: the function is switched on and this browser can run it. */
export function useParseSettings(): {
  on: boolean;
  settings: ParseSettings;
  set: (p: Partial<ParseSettings>) => void;
} {
  const flag = useFeature("imports_local");
  const [can, setCan] = useState(false);
  const [settings, setSettings] = useState<ParseSettings>(load);
  useEffect(() => {
    if (flag) void localParseAvailable().then(setCan);
  }, [flag]);
  const set = (p: Partial<ParseSettings>) =>
    setSettings((s) => {
      const next = { ...s, ...p };
      try {
        localStorage.setItem(KEY, JSON.stringify(next));
      } catch {
        /* a private window: the choice lasts until the page closes */
      }
      return next;
    });
  return { on: flag, settings, set };
}
