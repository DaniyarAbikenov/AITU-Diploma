/** What the app says after a step of «Мой путь». */
export type Reaction = {
  /** "reached" is the only one that asks to be closed; the rest pass by themselves. */
  kind: "reached" | "level" | "quest" | "topup";
  title: string;
  text: string;
};
