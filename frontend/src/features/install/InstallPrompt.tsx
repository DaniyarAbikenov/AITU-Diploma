import { useEffect, useState } from "react";
import { isMiniApp } from "@/shared/lib/telegram";
import { Download, Share } from "lucide-react";
import {
  Dialog,
  DialogActions,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import {
  allowInstallNudge,
  countVisit,
  installLater,
  promptInstall,
  useInstallNudge,
  useInstallWay,
} from "@/shared/lib/pwa";

const t = ru.pwa;

/** Safari on iPhone and iPad has no install question: the steps through «Поделиться». */
function IosSteps({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="navigator nav-dialog">
        <DialogHeader>
          <DialogTitle>{t.iosTitle}</DialogTitle>
          <DialogDescription>{t.iosText}</DialogDescription>
        </DialogHeader>
        <ol className="nav-install-steps">
          <li>
            {t.iosSteps[0]} <Share size={16} aria-label={t.iosShare} />
          </li>
          <li>{t.iosSteps[1]}</li>
          <li>{t.iosSteps[2]}</li>
        </ol>
        <DialogActions>
          <button className="nav-primary" onClick={onClose}>
            {t.iosDone}
          </button>
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}

/** Starts installing the way this browser can: its own question, or the steps for Safari. */
function useInstall() {
  const way = useInstallWay();
  const [steps, setSteps] = useState(false);
  const install = () => {
    if (way === "prompt") void promptInstall();
    else if (way === "ios") setSteps(true);
  };
  return { way, install, steps: <IosSteps open={steps} onClose={() => setSteps(false)} /> };
}

/**
 * «Установить приложение»: in the profile and in «Ещё» on a phone, whenever this browser can install it. Nothing when
 * it is already open as an installed app or the browser cannot install it.
 */
export function InstallButton({ className = "" }: { className?: string }) {
  const { way, install, steps } = useInstall();
  if (!way) return null;
  return (
    <>
      <button type="button" className={className} onClick={install}>
        <Download size={18} aria-hidden="true" /> {t.install}
      </button>
      {steps}
    </>
  );
}

/**
 * The notice that appears by itself (in the notices of the root, under the offline one): only when the navigator
 * allows it (allowInstallNudge), from the second visit, not again for 30 days after «Не сейчас».
 */
export function InstallNudge() {
  const show = useInstallNudge();
  const { install, steps } = useInstall();
  return (
    <>
      {show && (
        <div className="nav-notice" role="status">
          <Download size={16} aria-hidden="true" />
          <span>{t.nudge}</span>
          <div>
            <button className="nav-notice-yes" onClick={install}>
              {t.installShort}
            </button>
            <button onClick={installLater}>{t.notNow}</button>
          </div>
        </div>
      )}
      {steps}
    </>
  );
}

/** Counts the visit of a signed-in person and lets the notice appear while `allowed` holds. */
export function useInstallNudgeAllowed(allowed: boolean) {
  useEffect(() => {
    const ok = allowed && !isMiniApp(); // Telegram is already the app: there is nothing to install
    if (ok) countVisit();
    allowInstallNudge(ok);
    return () => allowInstallNudge(false);
  }, [allowed]);
}
