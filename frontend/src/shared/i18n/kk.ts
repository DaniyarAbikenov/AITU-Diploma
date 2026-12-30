/** Kazakh strings (partial: a key that is missing here is shown in Russian). Shape: see ru.ts. Parts are in kk/. */
import type { PartialDict } from "./ru";
import { mergeDict } from "./merge";
import { kkA } from "./kk/a";
import { kkB } from "./kk/b";
import { kkC } from "./kk/c";
import { kkD } from "./kk/d";
import { kkE } from "./kk/e";
import { kkF } from "./kk/f";
import { kkG } from "./kk/g";
import { kkH } from "./kk/h";
import { kkI } from "./kk/i";
import { kkJ } from "./kk/j";
import { kkK } from "./kk/k";
import { kkL } from "./kk/l";
import { kkM } from "./kk/m";
import { kkN } from "./kk/n";
import { kkO } from "./kk/o";
import { kkP } from "./kk/p";

const base: PartialDict = {
  ...kkA,
  ...kkB,
  ...kkC,
  ...kkD,
  ...kkE,
  ...kkF,
  ...kkG,
  ...kkH,
  ...kkI,
  ...kkJ,
  ...kkK,
  ...kkL,
  ...kkM,
  ...kkN,
  ...kkP,
};

export const kkDict: PartialDict = mergeDict(base, kkO);
