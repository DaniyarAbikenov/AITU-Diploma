/** English strings (partial: a key that is missing here is shown in Russian). Shape: see ru.ts. Parts are in en/. */
import type { PartialDict } from "./ru";
import { mergeDict } from "./merge";
import { enA } from "./en/a";
import { enB } from "./en/b";
import { enC } from "./en/c";
import { enD } from "./en/d";
import { enE } from "./en/e";
import { enF } from "./en/f";
import { enG } from "./en/g";
import { enH } from "./en/h";
import { enI } from "./en/i";
import { enJ } from "./en/j";
import { enK } from "./en/k";
import { enL } from "./en/l";
import { enM } from "./en/m";
import { enN } from "./en/n";
import { enO } from "./en/o";
import { enP } from "./en/p";

const base: PartialDict = {
  ...enA,
  ...enB,
  ...enC,
  ...enD,
  ...enE,
  ...enF,
  ...enG,
  ...enH,
  ...enI,
  ...enJ,
  ...enK,
  ...enL,
  ...enM,
  ...enN,
  ...enP,
};

export const enDict: PartialDict = mergeDict(base, enO);
