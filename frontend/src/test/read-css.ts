import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";

/** A stylesheet as the browser gets it: with the parts it imports, in order. */
export const readCss = (path: string): string =>
  readFileSync(path, "utf8").replace(/@import "(\.[^"]+)";/g, (_, part: string) =>
    readCss(join(dirname(path), part)),
  );
