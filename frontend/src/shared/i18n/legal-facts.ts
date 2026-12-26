/** The same in every language: who the operator is, where to write, how long data is kept. */
export const OPERATOR = "Абикенов Данияр Тимурович";
export const OPERATOR_EN = "Daniyar T. Abikenov";
export const ADDRESS = "г. Астана";
export const EMAIL = "daniyar@abikenov.com";
export const RETENTION_DAYS = 90;
export type LegalDoc = {
  title: string;
  updated: string;
  sections: { heading: string; body: (string | string[])[] }[];
};
