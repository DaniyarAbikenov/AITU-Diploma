import { fireEvent } from "@testing-library/react";

function openList(trigger: HTMLElement): HTMLElement[] {
  if (trigger.getAttribute("aria-expanded") !== "true") fireEvent.click(trigger);
  const id = trigger.getAttribute("aria-controls");
  const list = id ? document.getElementById(id) : null;
  if (!list) throw new Error(`the list of «${trigger.textContent}» did not open`);
  return Array.from(list.querySelectorAll<HTMLElement>('[role="option"]'));
}

/**
 * Picks an option in the app's drop-down list (components/ui/select.tsx) as a person does: opens the list with its
 * button and clicks the option. `option` is the option's value or its visible text.
 */
export function choose(trigger: HTMLElement, option: string) {
  const items = openList(trigger);
  const hit =
    items.find((x) => x.dataset.value === option) ??
    items.find((x) => x.textContent?.trim() === option);
  if (!hit) {
    throw new Error(
      `no option «${option}» in «${trigger.textContent}»: ${items.map((x) => x.textContent).join(", ")}`,
    );
  }
  fireEvent.click(hit);
}

/** The visible texts of a drop-down list's options, in order; the list is closed again after. */
export function optionTexts(trigger: HTMLElement): string[] {
  const texts = openList(trigger).map((x) => x.textContent?.trim() ?? "");
  fireEvent.click(trigger);
  return texts;
}

/** The values of a drop-down list's options, in order; the list is closed again after. */
export function optionValues(trigger: HTMLElement): string[] {
  const values = openList(trigger).map((x) => x.dataset.value ?? "");
  fireEvent.click(trigger);
  return values;
}
