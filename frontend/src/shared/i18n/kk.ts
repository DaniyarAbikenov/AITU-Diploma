/** Kazakh strings (partial: a key that is missing here is shown in Russian). Shape: see ru.ts. Parts are in kk/. */
import type { PartialDict } from "./ru";
import { kkA } from "./kk/a";
import { kkB } from "./kk/b";
import { kkC } from "./kk/c";
import { kkD } from "./kk/d";
import { kkE } from "./kk/e";
import { kkF } from "./kk/f";
import { kkG } from "./kk/g";
import { kkH } from "./kk/h";

export const kkDict: PartialDict = { ...kkA, ...kkB, ...kkC, ...kkD, ...kkE, ...kkF, ...kkG, ...kkH };
