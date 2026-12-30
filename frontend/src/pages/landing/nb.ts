/** Keeps a figure and its currency sign together: «41 000 ₸» never breaks in the middle. */
export const nb = (s: string) =>
  s.replace(/(\d) (?=\d{3}\b)/g, "$1\u00a0").replace(/ ₸/g, "\u00a0₸");
