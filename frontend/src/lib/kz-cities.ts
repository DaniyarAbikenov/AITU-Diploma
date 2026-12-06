/**
 * Cities of Kazakhstan: every city of republican, oblast and district significance (89, Baikonur is leased to
 * Russia and left out). Source: ru.wikipedia.org "Список городов Казахстана" (snapshot 2026-12-06, in turn built on
 * the statistics agency's data); regions are named as after the 2022 reform (области Абай, Жетісу, Ұлытау).
 * Russian names are the ones the product shows and stores in user.city; Kazakh names are only for search.
 * Status: 1 republican significance, 2 oblast centre, 3 oblast subordination, 4 district centre,
 * 5 district subordination.
 */
export interface KzCity {
  name: string;
  kz: string;
  region: string;
  status: 1 | 2 | 3 | 4 | 5;
}

/** Large cities shown as quick buttons; the rest is reachable through the search. */
export const QUICK_CITIES = [
  "Алматы",
  "Астана",
  "Шымкент",
  "Караганда",
  "Актобе",
  "Атырау",
  "Усть-Каменогорск",
  "Павлодар",
] as const;

const RAW: [string, string, string, number][] = [
  ["Абай", "", "Карагандинская область", 4],
  ["Акколь", "Ақкөл", "Акмолинская область", 4],
  ["Аксай", "Ақсай", "Западно-Казахстанская область", 4],
  ["Аксу", "Ақсу", "Павлодарская область", 3],
  ["Актау", "Ақтау", "Мангистауская область", 2],
  ["Актобе", "Ақтөбе", "Актюбинская область", 2],
  ["Алатау", "", "Алматинская область", 3],
  ["Алга", "Алға", "Актюбинская область", 4],
  ["Алматы", "", "город республиканского значения", 1],
  ["Алтай", "", "Восточно-Казахстанская область", 3],
  ["Арал", "", "Кызылординская область", 4],
  ["Аркалык", "Арқалық", "Костанайская область", 3],
  ["Арыс", "", "Туркестанская область", 3],
  ["Астана", "", "город республиканского значения", 1],
  ["Атбасар", "", "Акмолинская область", 4],
  ["Атырау", "", "Атырауская область", 2],
  ["Аягоз", "Аягөз", "область Абай", 4],
  ["Балхаш", "Балқаш", "Карагандинская область", 3],
  ["Булаево", "Булаев", "Северо-Казахстанская область", 4],
  ["Державинск", "Державин", "Акмолинская область", 4],
  ["Ерейментау", "", "Акмолинская область", 4],
  ["Есик", "Есік", "Алматинская область", 4],
  ["Есиль", "Есіл", "Акмолинская область", 4],
  ["Жанаозен", "Жаңаөзен", "Мангистауская область", 3],
  ["Жанатас", "Жаңатас", "Жамбылская область", 4],
  ["Жаркент", "", "область Жетісу", 4],
  ["Жезказган", "Жезқазған", "область Ұлытау", 2],
  ["Жем", "", "Актюбинская область", 5],
  ["Жетысай", "Жетісай", "Туркестанская область", 4],
  ["Житикара", "Жітіқара", "Костанайская область", 4],
  ["Зайсан", "Зайсаң", "Восточно-Казахстанская область", 4],
  ["Казалинск", "Қазалы", "Кызылординская область", 5],
  ["Кандыагаш", "Қандыағаш", "Актюбинская область", 4],
  ["Караганда", "Қарағанды", "Карагандинская область", 2],
  ["Каражал", "Қаражал", "область Ұлытау", 3],
  ["Каратау", "Қаратау", "Жамбылская область", 4],
  ["Каркаралинск", "Қарқаралы", "Карагандинская область", 4],
  ["Каскелен", "Қаскелең", "Алматинская область", 4],
  ["Кентау", "", "Туркестанская область", 4],
  ["Кокшетау", "Көкшетау", "Акмолинская область", 2],
  ["Конаев", "Қонаев", "Алматинская область", 2],
  ["Костанай", "Қостанай", "Костанайская область", 2],
  ["Косшы", "Қосшы", "Акмолинская область", 3],
  ["Кулсары", "Құлсары", "Атырауская область", 4],
  ["Курчатов", "", "область Абай", 3],
  ["Кызылорда", "Қызылорда", "Кызылординская область", 2],
  ["Ленгер", "Леңгір", "Туркестанская область", 4],
  ["Лисаковск", "", "Костанайская область", 4],
  ["Макинск", "", "Акмолинская область", 4],
  ["Мамлютка", "Мамлют", "Северо-Казахстанская область", 4],
  ["Павлодар", "", "Павлодарская область", 2],
  ["Петропавловск", "Петропавл", "Северо-Казахстанская область", 2],
  ["Приозёрск", "Приозерск", "Карагандинская область", 3],
  ["Риддер", "", "Восточно-Казахстанская область", 3],
  ["Рудный", "", "Костанайская область", 3],
  ["Сарань", "Саран", "Карагандинская область", 3],
  ["Сарканд", "Сарқант", "область Жетісу", 4],
  ["Сарыагаш", "Сарыағаш", "Туркестанская область", 4],
  ["Сатпаев", "Сәтбаев", "область Ұлытау", 3],
  ["Семей", "", "область Абай", 2],
  ["Сергеевка", "Сергеев", "Северо-Казахстанская область", 4],
  ["Серебрянск", "", "Восточно-Казахстанская область", 3],
  ["Степногорск", "", "Акмолинская область", 3],
  ["Степняк", "", "Акмолинская область", 4],
  ["Тайынша", "", "Северо-Казахстанская область", 4],
  ["Талгар", "Талғар", "Алматинская область", 4],
  ["Талдыкорган", "Талдықорған", "область Жетісу", 2],
  ["Тараз", "", "Жамбылская область", 2],
  ["Текели", "Текелі", "область Жетісу", 3],
  ["Темир", "Темір", "Актюбинская область", 5],
  ["Темиртау", "Теміртау", "Карагандинская область", 3],
  ["Тобыл", "", "Костанайская область", 4],
  ["Туркестан", "Түркістан", "Туркестанская область", 2],
  ["Уральск", "Орал", "Западно-Казахстанская область", 2],
  ["Усть-Каменогорск", "Өскемен", "Восточно-Казахстанская область", 2],
  ["Ушарал", "Үшарал", "область Жетісу", 4],
  ["Уштобе", "Үштөбе", "область Жетісу", 4],
  ["Форт-Шевченко", "", "Мангистауская область", 3],
  ["Хромтау", "", "Актюбинская область", 4],
  ["Шалкар", "Шалқар", "Актюбинская область", 4],
  ["Шар", "", "область Абай", 3],
  ["Шардара", "", "Туркестанская область", 4],
  ["Шахтинск", "", "Карагандинская область", 3],
  ["Шемонаиха", "", "Восточно-Казахстанская область", 4],
  ["Шу", "", "Жамбылская область", 4],
  ["Шымкент", "", "город республиканского значения", 1],
  ["Щучинск", "", "Акмолинская область", 4],
  ["Экибастуз", "Екібастұз", "Павлодарская область", 3],
  ["Эмба", "Ембі", "Актюбинская область", 5],
];

export const KZ_CITIES: readonly KzCity[] = RAW.map(([name, kz, region, status]) => ({
  name,
  kz,
  region,
  status: status as KzCity["status"],
}));

const LATIN: Record<string, string> = {
  а: "a",
  ә: "a",
  б: "b",
  в: "v",
  г: "g",
  ғ: "g",
  д: "d",
  е: "e",
  ж: "zh",
  з: "z",
  и: "i",
  і: "i",
  й: "i",
  к: "k",
  қ: "k",
  л: "l",
  м: "m",
  н: "n",
  ң: "n",
  о: "o",
  ө: "o",
  п: "p",
  р: "r",
  с: "s",
  т: "t",
  у: "u",
  ұ: "u",
  ү: "u",
  ф: "f",
  х: "h",
  һ: "h",
  ц: "ts",
  ч: "ch",
  ш: "sh",
  щ: "sh",
  ы: "i",
  э: "e",
  ю: "iu",
  я: "ia",
  ъ: "",
  ь: "",
};

const KZ_TO_RU: Record<string, string> = {
  ә: "а",
  ғ: "г",
  қ: "к",
  ң: "н",
  ө: "о",
  ұ: "у",
  ү: "у",
  һ: "х",
  і: "и",
};

/** Lower case, ё→е, Kazakh letters folded to Russian ones, no spaces/hyphens/apostrophes. */
export function foldCyrillic(s: string): string {
  return s
    .toLowerCase()
    .replace(/ё/g, "е")
    .replace(/[әғқңөұүһі]/g, (c) => KZ_TO_RU[c] ?? c)
    .replace(/[\s\-'’`]+/g, "");
}

/** Loose Latin form, the same for a Latin query and for a transliterated name: Almaty ≈ Almati, Qaraghandy ≈ Karagandy. */
export function foldLatin(s: string): string {
  return s
    .toLowerCase()
    .replace(/[әă]/g, "a")
    .replace(/[ıİ]/g, "i")
    .replace(/q/g, "k")
    .replace(/gh|ğ/g, "g")
    .replace(/kh|x/g, "h")
    .replace(/w/g, "v")
    .replace(/y/g, "i")
    .replace(/[\s\-'’`]+/g, "");
}

function toLatin(s: string): string {
  return foldLatin([...s.toLowerCase().replace(/ё/g, "е")].map((c) => LATIN[c] ?? c).join(""));
}

interface Indexed {
  city: KzCity;
  cyr: string;
  lat: string;
}

const INDEX: Indexed[] = KZ_CITIES.map((city) => ({
  city,
  cyr: foldCyrillic(`${city.name} ${city.kz}`),
  lat: `${toLatin(city.name)} ${toLatin(city.kz || city.name)}`,
}));

const isCyrillic = (s: string) => /[а-яёәғқңөұүһі]/i.test(s);

/**
 * Search by substring, ignoring case, ё/е, spaces and hyphens; the query may be Russian, Kazakh or Latin.
 * Names that start with the query go first, then the rest by size of the city status, then alphabetically.
 */
export function searchCities(query: string): KzCity[] {
  const raw = query.trim();
  if (!raw) return [];
  const cyr = isCyrillic(raw);
  const needle = cyr ? foldCyrillic(raw) : foldLatin(raw);
  if (!needle) return [];
  const hits: { city: KzCity; starts: boolean }[] = [];
  for (const it of INDEX) {
    if (cyr) {
      const i = it.cyr.indexOf(needle);
      if (i >= 0)
        hits.push({
          city: it.city,
          starts: it.cyr.startsWith(needle) || it.cyr.includes(" " + needle),
        });
    } else {
      const names = it.lat.split(" ");
      if (names.some((n) => n.includes(needle)))
        hits.push({ city: it.city, starts: names.some((n) => n.startsWith(needle)) });
    }
  }
  return hits
    .sort(
      (a, b) =>
        Number(b.starts) - Number(a.starts) ||
        a.city.status - b.city.status ||
        a.city.name.localeCompare(b.city.name, "ru"),
    )
    .map((h) => h.city);
}

/** The place the user already has, if it is one of the known cities (compared loosely). */
export function findCity(name: string | null | undefined): KzCity | undefined {
  if (!name) return undefined;
  const key = foldCyrillic(name);
  return KZ_CITIES.find(
    (c) => foldCyrillic(c.name) === key || (c.kz && foldCyrillic(c.kz) === key),
  );
}
