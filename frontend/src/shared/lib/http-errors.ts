/** Readable reasons for failed requests. The browser itself only says «Failed to fetch» when the connection breaks
 * or an answer has no CORS headers (a proxy error page, a host that ran out of memory); say what is likely instead. */

export const MAX_UPLOAD_MB = 10;
/** A free host may need a minute to wake up and then parse a long statement slowly. */
export const UPLOAD_TIMEOUT_MS = 150_000;

export function uploadSizeError(file: { size: number }): string | null {
  if (file.size <= MAX_UPLOAD_MB * 1024 * 1024) return null;
  const mb = (file.size / (1024 * 1024)).toFixed(1).replace(".", ",");
  return `Файл ${mb} МБ: максимум ${MAX_UPLOAD_MB} МБ. Загрузите выписку по частям, например по месяцам.`;
}

export function networkMessage(err: unknown, upload: boolean): string {
  const name = (err as { name?: string } | null)?.name;
  if (name === "TimeoutError" || name === "AbortError") {
    return upload
      ? "Сервер слишком долго разбирает файл. Подождите минуту и повторите; если не помогает, загрузите выписку по частям (например, по месяцам)."
      : "Сервер слишком долго отвечает. Повторите через минуту.";
  }
  return upload
    ? "Сервер не ответил. Возможно, он только просыпается (это до минуты) или ему не хватило памяти на большую выписку. Повторите через минуту; если не помогает, загрузите выписку по частям."
    : "Нет связи с сервером. Проверьте интернет и повторите; если сервер только просыпается, это займёт до минуты.";
}

/** Another tab or the installed app signed in as someone else: this page must not save into that account. */
export const OTHER_ACCOUNT_MESSAGE =
  "В этом браузере вошли под другим аккаунтом. Обновите страницу.";

export function retryAfterText(seconds: number): string {
  if (!(seconds > 0)) return "позже";
  const min = Math.ceil(seconds / 60);
  return min <= 1 ? "минуту" : `${min} мин.`;
}

/** `detail` is the server's own message (problem+json); it wins when the server wrote one in a body we could read. */
export function statusMessage(
  status: number,
  detail: string | undefined,
  retryAfter: number,
): string {
  if (status === 413)
    return detail || `Файл или запрос слишком большой (максимум ${MAX_UPLOAD_MB} МБ для файла).`;
  if (status === 429)
    return `Слишком много попыток. Подождите ${retryAfterText(retryAfter)} и повторите.`;
  if (detail) return detail;
  if (status === 502 || status === 503 || status === 504)
    return "Сервер сейчас недоступен или перезапускается (на бесплатном тарифе это бывает). Повторите через минуту.";
  if (status >= 500) return "Что-то пошло не так на сервере. Повторите позже.";
  return `Ошибка ${status}`;
}
