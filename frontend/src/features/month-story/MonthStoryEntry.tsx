import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as Dialog from "@radix-ui/react-dialog";
import { Film } from "lucide-react";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { monthGenitive, storyMonthFor } from "@/shared/lib/month-story";
import type { Tab } from "@/shared/model/model";
import { MonthStory } from "./MonthStory";
import "./month-story.css";

const t = ru.story;

/** Opens the story of a month: loads it, tells the server what was seen, and stays quiet when there is nothing to show. */
export function MonthStoryHost({
  period,
  onClose,
  go,
}: {
  period: string;
  onClose: () => void;
  go: (tab: Tab, extra?: Record<string, string | null>) => void;
}) {
  const qc = useQueryClient();
  const story = useQuery(q.monthStory(period));
  const opened = useRef(false);
  const seen = (completed: boolean) => {
    api
      .storySeen(period, completed)
      .then(() => qc.invalidateQueries({ queryKey: ["stories", "banner"] }))
      .catch(() => undefined); // a lost note about a view must not break the story
  };
  useEffect(() => {
    if (story.data?.eligible && !opened.current) {
      opened.current = true;
      seen(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per opened story
  }, [story.data?.eligible]);
  if (story.data?.eligible) {
    return (
      <MonthStory
        story={story.data}
        onClose={onClose}
        onSeen={seen}
        onReminder={() => {
          onClose();
          go("dates");
        }}
      />
    );
  }
  const text = story.isPending ? t.loading : story.isError ? t.failed : t.unavailable;
  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="nv-story-overlay" />
        <Dialog.Content
          className="navigator nv-story nv-story-bg-1"
          aria-describedby="nv-story-note"
        >
          <Dialog.Title className="nv-story-head">{t.dialog}</Dialog.Title>
          <p id="nv-story-note" className="nv-story-text" aria-live="polite">
            {text}
          </p>
          <button type="button" className="nav-text-button" onClick={onClose}>
            {t.close}
          </button>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** «Итоги сентября готовы» on the overview; nothing while the server offers no month. */
export function MonthStoryBanner({ go }: { go: Parameters<typeof MonthStoryHost>[0]["go"] }) {
  const banner = useQuery(q.storyBanner);
  const [open, setOpen] = useState<string | null>(null);
  const period = banner.data?.period;
  if (!period && !open) return null;
  return (
    <>
      {period && (
        <section className="nav-panel nv-story-banner" aria-label={t.banner(monthGenitive(period))}>
          <div>
            <h2>{t.banner(monthGenitive(period))}</h2>
            <p className="nav-small">{t.bannerText}</p>
          </div>
          <button type="button" className="nav-primary" onClick={() => setOpen(period)}>
            {t.open}
          </button>
        </section>
      )}
      {open && <MonthStoryHost period={open} go={go} onClose={() => setOpen(null)} />}
    </>
  );
}

/** «Итоги месяца» in the operations: the month chosen there if it is over, else the last one over. */
export function MonthStoryButton({
  month,
  today,
  go,
}: {
  month: string | null;
  today: string;
  go: Parameters<typeof MonthStoryHost>[0]["go"];
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="nav-secondary" onClick={() => setOpen(true)}>
        <Film size={16} aria-hidden="true" /> <span>{t.button}</span>
      </button>
      {open && (
        <MonthStoryHost
          period={storyMonthFor(month, today)}
          go={go}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
