import { ChevronDown, PencilLine, Plus, Upload } from "lucide-react";
import * as Popover from "@radix-ui/react-popover";
import { ru } from "@/shared/i18n/ru";
import type { PlusActions } from "./PlusMenu";

/** The one green «Добавить» of the top bar: a menu with the ways to add data (the phone's «+» offers the same). */
export function AddMenu({ actions }: { actions: PlusActions }) {
  return (
    <Popover.Root>
      <Popover.Trigger className="nav-primary nav-add-button" data-tour="add-operation">
        <Plus size={18} aria-hidden="true" />
        <span className="nav-action-text">{ru.nav.add}</span>
        <ChevronDown size={16} aria-hidden="true" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          className="navigator nav-account-menu nav-add-menu"
          align="end"
          sideOffset={8}
        >
          <Popover.Close asChild>
            <button type="button" onClick={actions.manual}>
              <PencilLine size={18} aria-hidden="true" />
              {ru.crud.tx.add}
            </button>
          </Popover.Close>
          {actions.statement && (
            <Popover.Close asChild>
              <button type="button" onClick={actions.statement}>
                <Upload size={18} aria-hidden="true" />
                {ru.tools.importButton}
              </button>
            </Popover.Close>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** The button's place while the data it needs is loading: the same size, not shown, so the avatar next to it stays put. */
export function AddMenuHold() {
  return (
    <span
      className="nav-primary nav-add-button"
      aria-hidden="true"
      style={{ visibility: "hidden" }}
    >
      <Plus size={18} />
      <span className="nav-action-text">{ru.nav.add}</span>
      <ChevronDown size={16} />
    </span>
  );
}
