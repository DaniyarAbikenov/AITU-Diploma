"""Facts of the insight cards (insights/evaluators, services/gap_radar.message) in kk and en.

The evaluators build Russian sentences from numbers, dates and names. Each sentence shape is listed here once:
`{}` stands for the part the evaluator filled in (a sum, a date, a name), `{1}`, `{2}` in the translation put it back.
A sentence that matches no shape is shown in Russian, never dropped. Dates (dd.mm.yyyy), sums and names pass through;
Russian month names and counted nouns inside the pieces are translated in a last pass."""
import re
from functools import lru_cache

from app.core import lang

# (Russian shape, Kazakh, English)
T: list[tuple[str, str, str]] = [
    # addendum
    ("За последние 7 дней в среднем {} в день при потолке {} до {}.",
     "Соңғы 7 күнде орта есеппен күніне {1}, шегі {2}, {3} дейін.",
     "Over the last 7 days the average is {1} a day against the ceiling of {2} until {3}."),
    ("По плану месяца свободно {}; {} не хватает — можно направить до {}.",
     "Ай жоспары бойынша {1} бос; {2} жетпейді — {3} дейін бағыттауға болады.",
     "By the month's plan {1} is free; {2} is short — up to {3} can be directed there."),
    ("В {} пришло {}; по вашему правилу к оплате: {}.",
     "{1} айында {2} түсті; сіздің ережеңіз бойынша төленетіні: {3}.",
     "In {1} {2} arrived; by your rule the amount to pay is: {3}."),
    ("За {} в операциях дохода {} при ожидаемом {}, а платежи по кредитам {}. Часть поступлений может быть помечена как переводы между своими счетами или не загружена.",
     "{1} үшін операцияларда табыс {2}, күтілгені {3}, ал несие төлемдері {4}. Түсімдердің бір бөлігі өз шоттар арасындағы аударым деп белгіленген немесе жүктелмеген болуы мүмкін.",
     "For {1} the operations show income of {2} against the expected {3}, and loan payments of {4}. Some receipts may be marked as transfers between your own accounts or not uploaded."),
    ("За {} в операциях дохода {}, а платежи по кредитам {}. Часть поступлений может быть помечена как переводы между своими счетами или не загружена.",
     "{1} үшін операцияларда табыс {2}, ал несие төлемдері {3}. Түсімдердің бір бөлігі өз шоттар арасындағы аударым деп белгіленген немесе жүктелмеген болуы мүмкін.",
     "For {1} the operations show income of {2}, and loan payments of {3}. Some receipts may be marked as transfers between your own accounts or not uploaded."),
    ("Пора пополнить: {}.", "Толықтыратын уақыт: {1}.", "Time to top up: {1}."),
    # calendar
    ("До {} не хватит около {}.", "{1} дейін шамамен {2} жетпейді.", "Until {1} about {2} will be short."),
    ("Сейчас на счетах {}", "Қазір шоттарда {1}", "Now on the accounts {1}"),
    ("До {} уйдёт {} (платежи и траты)", "{1} дейін {2} кетеді (төлемдер мен шығындар)", "Until {1} {2} will go out (payments and spending)"),
    ("Плановый доход {} учтён со дня после прихода", "Жоспарлы табыс {1} түскеннен кейінгі күннен бастап ескерілген", "The planned income of {1} is counted from the day after it arrives"),
    ("Не хватает {}", "Жетпейді {1}", "Short by {1}"),
    ("{} придёт не меньше {}", "{1} кемінде {2} келеді", "At least {2} arrives on {1}"),
    ("С {} до {} нужно {}", "{1} бастап {2} дейін {3} қажет", "From {1} to {2} you need {3}"),
    ("{} сходятся платежи на {} ({}), а доступно {}.", "{1} күні {2} төлем жиналады ({3}), ал қолжетімдісі {4}.", "On {1} payments of {2} fall together ({3}), while {4} is available."),
    ("Платёж выпадает на выходной: {}. Как его проведёт банк или получатель, неизвестно.",
     "Төлем демалыс күніне түседі: {1}. Банк немесе алушы оны қалай өткізетіні белгісіз.",
     "A payment falls on a day off: {1}. How the bank or the recipient will process it is unknown."),
    ("Срок прошёл, оплата не отмечена: {}.", "Мерзімі өтті, төлем белгіленбеген: {1}.", "The date has passed, payment is not marked: {1}."),
    ("До первой выплаты {} в следующем месяце нужно {}, а к концу этого месяца ожидается {}.",
     "Келесі айдағы бірінші төлемге {1} дейін {2} қажет, ал осы айдың соңына {3} күтіледі.",
     "Before the first payout on {1} next month you need {2}, and by the end of this month {3} is expected."),
    # cashflow
    ("Доступно на текущих счетах и наличными {} на {}.", "Ағымдағы шоттарда және қолма-қол {1} қолжетімді, {2} күніне.", "Available on current accounts and in cash: {1} as of {2}."),
    ("До {} остаток после подтверждённых платежей опускается ниже нуля на {}.",
     "{1} дейін расталған төлемдерден кейінгі қалдық нөлден {2} төмен түседі.",
     "Until {1} the balance after confirmed payments falls below zero by {2}."),
    ("Чтобы покрыть подтверждённые платежи до {}, не хватает {}.", "{1} дейінгі расталған төлемдерді жабу үшін {2} жетпейді.", "To cover confirmed payments until {1}, {2} is short."),
    ("Потолок трат: не больше {} в день до {}.", "Шығын шегі: {2} дейін күніне {1} артық емес.", "Spending ceiling: no more than {1} a day until {2}."),
    ("На {} платёж «{}» {}, а на текущих счетах и наличными к этому дню останется {}.",
     "{1} күні «{2}» төлемі {3}, ал ағымдағы шоттар мен қолма-қол ақшада сол күнге {4} қалады.",
     "On {1} the payment “{2}” is {3}, and by that day current accounts and cash will hold {4}."),
    ("До {} платежей в тенге на {}, а тенге на текущих счетах {}; остальное в валюте ({}).",
     "{1} дейін теңгедегі төлемдер {2}, ал ағымдағы шоттардағы теңге {3}; қалғаны валютада ({4}).",
     "Until {1} tenge payments are {2}, and tenge on current accounts is {3}; the rest is in foreign currency ({4})."),
    ("Без новых поступлений доступных денег хватит примерно на {} дн. (обязательные расходы {} в месяц и подтверждённые платежи).",
     "Жаңа түсімсіз қолжетімді ақша шамамен {1} күнге жетеді (айына міндетті шығыстар {2} және расталған төлемдер).",
     "Without new receipts the available money lasts about {1} days (mandatory expenses of {2} a month and confirmed payments)."),
    # gap_radar.message
    ("{} не хватит около {} ₸: в этот день {} {} ₸, а {} придёт {}",
     "{1} шамамен {2} ₸ жетпейді: сол күні {3} {4} ₸, ал {5} {6} келеді",
     "On {1} about {2} ₸ will be short: that day {3} {4} ₸, and the {5} arrives on {6}"),
    ("{} не хватит около {} ₸ на платежи и ежедневные нужды, а {} придёт {}",
     "{1} шамамен {2} ₸ жетпейді (төлемдер мен күнделікті қажеттіліктерге), ал {3} {4} келеді",
     "On {1} about {2} ₸ will be short for payments and daily needs, and the {3} arrives on {4}"),
    ("{} не хватит около {} ₸: в этот день {} {} ₸, а подтверждённой выплаты до этого дня нет",
     "{1} шамамен {2} ₸ жетпейді: сол күні {3} {4} ₸, ал сол күнге дейін расталған төлем жоқ",
     "On {1} about {2} ₸ will be short: that day {3} {4} ₸, and there is no confirmed payout before it"),
    ("{} не хватит около {} ₸ на платежи и ежедневные нужды, а подтверждённой выплаты до этого дня нет",
     "{1} шамамен {2} ₸ жетпейді (төлемдер мен күнделікті қажеттіліктерге), ал сол күнге дейін расталған төлем жоқ",
     "On {1} about {2} ₸ will be short for payments and daily needs, and there is no confirmed payout before it"),
    # data quality
    ("Заполнено {} из {}: не хватает — {}.", "Толтырылған: {2} ішінен {1}; жетпейді — {3}.", "Filled in {1} of {2}; missing: {3}."),
    ("Остаток счёта «{}» известен на {} — {} дн. назад.", "«{1}» шотының қалдығы {2} күніне белгілі — {3} күн бұрын.", "The balance of the account “{1}” is known as of {2}, {3} days ago."),
    ("За 30 дней {} на {} ({} % расходов) с неуверенной категорией.", "30 күнде санаты сенімсіз {1}, {2} ({3} % шығыс).", "In 30 days {1} totalling {2} ({3} % of spending) have an uncertain category."),
    ("Дата разблокировки депозита «{}» ({}) прошла, но заморозка не снята.", "«{1}» депозитін ашу күні ({2}) өтті, бірақ қатыру алынбаған.", "The unlock date of the deposit “{1}” ({2}) has passed, but the freeze is not removed."),
    ("Остаток долга не указан у {} из {} кредитов: {}.", "{2} несиенің {1} бойынша қарыз қалдығы көрсетілмеген: {3}.", "The debt balance is missing for {1} of {2} loans: {3}."),
    # debts and reserve
    ("Платежи по кредитам {} за {} — {} % дохода месяца ({}).", "{2} үшін несие төлемдері {1} — айлық табыстың {3} %-ы ({4}).", "Loan payments of {1} for {2} are {3} % of the month's income ({4})."),
    ("{} по кредитам на {} за 60 дней не связаны ни с одним подтверждённым кредитом.", "60 күндегі несие бойынша {1}, {2}, ешбір расталған несиемен байланыспаған.", "{1} on loans totalling {2} over 60 days are not linked to any confirmed loan."),
    ("Не найдена оплата: {}.", "Төлем табылмады: {1}.", "Payment not found: {1}."),
    ("Доступный резерв {} — это {} мес. обязательных расходов при цели {} мес. (настройка в профиле).",
     "Қолжетімді қор {1} — бұл міндетті шығыстардың {2} айы, мақсат {3} ай (баптау профильде).",
     "The available reserve of {1} is {2} months of mandatory expenses against a target of {3} months (set in the profile)."),
    ("До целевого резерва {} не хватает {}.", "{1} мақсатты қорға {2} жетпейді.", "{2} is short of the target reserve of {1}."),
    ("Накоплений {}, но сейчас доступно только {}: остальное заморожено на депозитах, а месяц обязательных расходов — {}.",
     "Жинақ {1}, бірақ қазір тек {2} қолжетімді: қалғаны депозиттерде қатырылған, ал бір айлық міндетті шығыс — {3}.",
     "Savings are {1}, but only {2} is available now: the rest is frozen on deposits, and a month of mandatory expenses is {3}."),
    # goals and events
    ("До цели «{}» не хватает {} (накоплено {} из {}).", "«{1}» мақсатына {2} жетпейді (жиналғаны {4} ішінен {3}).", "The goal “{1}” is {2} short ({3} saved of {4})."),
    ("До цели «{}» осталось {}; при нынешнем темпе ({}) цель будет набрана: {}; чтобы успеть к сроку ({}) — {} в месяц.",
     "«{1}» мақсатына {2} қалды; қазіргі қарқынмен ({3}) мақсат жиналады: {4}; мерзімге ({5}) үлгеру үшін — айына {6}.",
     "{2} left to the goal “{1}”; at the current pace ({3}) it will be reached: {4}; to make the deadline ({5}) you need {6} a month."),
    ("До цели «{}» осталось {}; при нынешнем темпе дата пока не определена; чтобы успеть к сроку ({}) — {} в месяц.",
     "«{1}» мақсатына {2} қалды; қазіргі қарқынмен күні әзірге анықталмаған; мерзімге ({3}) үлгеру үшін — айына {4}.",
     "{2} left to the goal “{1}”; at the current pace the date is not determined yet; to make the deadline ({3}) you need {4} a month."),
    ("в среднем {} в месяц за {} мес.", "{2} ай ішінде орта есеппен айына {1}", "on average {1} a month over {2} months"),
    ("по плану {} в месяц", "жоспар бойынша айына {1}", "{1} a month as planned"),
    (" Расчёт без доходности.", " Есеп табыстылықсыз.", " The calculation ignores returns."),
    ("Чтобы успеть ко всем целям в срок, нужно {} в месяц, а после обязательных трат остаётся {}.",
     "Барлық мақсатқа мерзімінде үлгеру үшін айына {1} қажет, ал міндетті шығыстардан кейін {2} қалады.",
     "To meet all goals on time you need {1} a month, and after mandatory spending {2} is left."),
    ("Взносы в цели {} в месяц больше свободного остатка {}. По порядку сроков хватает на: {}.",
     "Мақсаттарға айына {1} жарна бос қалдықтан {2} көп. Мерзім реті бойынша жететіні: {3}.",
     "Goal contributions of {1} a month exceed the free balance of {2}. In order of deadlines there is enough for: {3}."),
    ("Чтобы к {} собрать {} на «{}», откладывайте примерно {} в месяц ({} мес.).",
     "{1} дейін «{3}» үшін {2} жинау үшін айына шамамен {4} қойыңыз ({5} ай).",
     "To collect {2} for “{3}” by {1}, set aside about {4} a month ({5} months)."),
    # plan
    ("Осторожный доход месяца {} и доступные {} меньше плана обязательных трат {} на {}.",
     "Айдың сақ табысы {1} және қолжетімді {2} міндетті шығыс жоспарынан {3} аз, айырма {4}.",
     "The month's cautious income of {1} and the available {2} are below the mandatory spending plan of {3} by {4}."),
    ("Ожидаемая выплата не найдена в операциях: {}.", "Күтілген төлем операциялардан табылмады: {1}.", "The expected payout was not found in operations: {1}."),
    ("«{}» за {}", "«{1}», {2}", "“{1}” for {2}"),
    ("«{}» на {} до {}", "«{1}» {2}, {3} дейін", "“{1}”: {2} by {3}"),
    ("«{}» {} за {}", "«{1}» {2}, {3}", "“{1}” {2} for {3}"),
    ("Для текущего плана (обязательное {} и взносы в цели {}) нужен доход {} в месяц, осторожная оценка дохода — {}.",
     "Ағымдағы жоспар үшін (міндетті {1} және мақсаттарға жарна {2}) айына {3} табыс қажет, табыстың сақ бағасы — {4}.",
     "The current plan (mandatory {1} and goal contributions {2}) needs an income of {3} a month; the cautious income estimate is {4}."),
    ("За {} поступило {}, потрачено {}: минус {}.", "{1} үшін {2} түсті, {3} жұмсалды: минус {4}.", "In {1} {2} came in and {3} was spent: minus {4}."),
    ("План месяца: осторожный доход {} − обязательное {} − взносы в цели {} = {}.",
     "Ай жоспары: сақ табыс {1} − міндетті {2} − мақсаттарға жарна {3} = {4}.",
     "Month plan: cautious income {1} − mandatory {2} − goal contributions {3} = {4}."),
    ("С начала месяца переменные траты {} при плане к этому дню {}: больше на {}.",
     "Ай басынан бергі айнымалы шығындар {1}, осы күнге жоспар {2}: {3} артық.",
     "Since the start of the month variable spending is {1} against a plan of {2} for this day: {3} more."),
    ("Чтобы план сошёлся с осторожным доходом, нужно сократить траты или взносы на {} в месяц.",
     "Жоспар сақ табысқа сәйкес келуі үшін шығындарды немесе жарналарды айына {1} азайту керек.",
     "For the plan to match the cautious income, cut spending or contributions by {1} a month."),
    # transactions
    ("Счёт «{}»: остаток на {} расходится с суммой операций с {} на {}.",
     "«{1}» шоты: {2} күнгі қалдық {3} бастап операциялар сомасынан {4} өзгеше.",
     "Account “{1}”: the balance on {2} differs from the sum of operations since {3} by {4}."),
    ("{} «себе» на {} без второй половины на другом вашем счёте.", "«Өзіме» аударымдар: {1}, {2}, басқа шотыңызда екінші жартысы жоқ.", "{1} “to myself” totalling {2} without the other half on another of your accounts."),
    ("В целях записано {}, а на накопительных счетах и депозитах {}: не обеспечено {}.",
     "Мақсаттарда {1} жазылған, ал жинақ шоттары мен депозиттерде {2}: қамтамасыз етілмегені {3}.",
     "Goals hold {1}, while savings accounts and deposits hold {2}: {3} is not backed."),
    ("{} в валюте, отличной от валюты своего счёта: они не входят в итоги в тенге.",
     "Шот валютасынан өзгеше валютада {1}: олар теңгедегі қорытындыға кірмейді.",
     "{1} in a currency different from the account's: they are not included in the tenge totals."),
    # earmark, goals steps, dream steps
    ("Счёт «{}» не привязан к платежу «{}» ({} до {}). Если деньги на него уже отложены, укажите это в платеже: они не будут считаться запасом спокойствия.",
     "«{1}» шоты «{2}» төлеміне байланбаған ({4} дейін {3}). Ақша онда бөлініп қойылған болса, оны төлемде көрсетіңіз: ол тыныштық қорына есептелмейді.",
     "The account “{1}” is not linked to the payment “{2}” ({3} until {4}). If the money is already set aside there, say so in the payment: it will not count as peace-of-mind reserve."),
    ("Шаг к цели «{}»: +{} за неделю, накоплено {} из {} ({} %).", "«{1}» мақсатына қадам: аптасына +{2}, {4} ішінен {3} жиналды ({5} %).", "A step towards the goal “{1}”: +{2} in a week, {3} saved of {4} ({5} %)."),
    (" Цель набрана.", " Мақсат жиналды.", " The goal is reached."),
    (" Пройден рубеж {} %.", " {1} % межеден өтті.", " The {1} % milestone is passed."),
    (" При нынешнем темпе цель будет набрана: {}, к сроку успеваете.", " Қазіргі қарқынмен мақсат жиналады: {1}, мерзімге үлгересіз.", " At the current pace the goal will be reached: {1}, you are on time."),
    ("Шаг к мечте «{}»: на этап {} «{}» пришло {} за неделю, накоплено {} из {}.",
     "«{1}» арманына қадам: {2}-кезең «{3}» үшін аптасына {4} келді, {6} ішінен {5} жиналды.",
     "A step towards the dream “{1}”: stage {2} “{3}” received {4} in a week, {5} saved of {6}."),
    (" Все этапы при нынешнем темпе: {} — {}.", " Барлық кезең қазіргі қарқынмен: {1} — {2}.", " All stages at the current pace: {1} — {2}."),
    (" Все этапы при нынешнем темпе: {}.", " Барлық кезең қазіргі қарқынмен: {1}.", " All stages at the current pace: {1}."),
    # macro
    ("Базовая ставка НБ РК {} % (с {}), инфляция за {} {} % к году назад: разница {}.",
     "ҚР ҰБ базалық мөлшерлемесі {1} % ({2} бастап), {3} инфляциясы жыл бұрынғыға {4} %: айырма {5}.",
     "The NBK base rate is {1} % (since {2}), inflation for {3} is {4} % year on year: the difference is {5}."),
    (" Деньги на текущих счетах ({}) без процентов за год теряют в покупательной способности около {}.",
     " Ағымдағы шоттардағы ақша ({1}) пайызсыз бір жылда сатып алу қабілетінің шамамен {2} жоғалтады.",
     " Money on current accounts ({1}) without interest loses about {2} of purchasing power over a year."),
    (" Ставка ниже инфляции: процентный доход по ставке НБ не покрывает рост цен. Деньги на текущих счетах ({}) за год теряют в покупательной способности около {}.",
     " Мөлшерлеме инфляциядан төмен: ҰБ мөлшерлемесі бойынша пайыздық табыс баға өсімін жаппайды. Ағымдағы шоттардағы ақша ({1}) бір жылда сатып алу қабілетінің шамамен {2} жоғалтады.",
     " The rate is below inflation: interest at the NBK rate does not cover the rise in prices. Money on current accounts ({1}) loses about {2} of purchasing power over a year."),
    ("Курс НБ РК {}: {} ₸ месяц назад, {} ₸ на {} ({} %). Ваши платежи в этой валюте стали в тенге {} примерно на {} в месяц.",
     "ҚР ҰБ бағамы {1}: бір ай бұрын {2} ₸, {4} күні {3} ₸ ({5} %). Осы валютадағы төлемдеріңіз теңгемен айына шамамен {7} {6} болды.",
     "NBK rate {1}: {2} ₸ a month ago, {3} ₸ on {4} ({5} %). Your payments in this currency became {6} in tenge by about {7} a month."),
    ("Инфляция за {} {} % к году назад. Если доход {} в месяц не изменится, через год на него можно будет купить примерно на {} в месяц меньше нынешнего. В прогнозе доход сейчас не индексируется.",
     "{1} инфляциясы жыл бұрынғыға {2} %. Айына {3} табыс өзгермесе, бір жылдан кейін оған қазіргіден айына шамамен {4} аз сатып алуға болады. Болжамда табыс қазір индекстелмейді.",
     "Inflation for {1} is {2} % year on year. If an income of {3} a month does not change, in a year it will buy about {4} a month less than now. The forecast does not index income now."),
    ("Ставка по счёту «{}» {} % годовых, инфляция за {} {} % к году назад: разница {}. Деньги на счёте ({}) растут в номинале медленнее цен. Ставку вы указали сами, условия вклада могли измениться.",
     "«{1}» шотының мөлшерлемесі жылдық {2} %, {3} инфляциясы жыл бұрынғыға {4} %: айырма {5}. Шоттағы ақша ({6}) номиналда бағадан баяу өседі. Мөлшерлемені өзіңіз көрсеттіңіз, депозит шарттары өзгерген болуы мүмкін.",
     "The rate on the account “{1}” is {2} % a year, inflation for {3} is {4} % year on year: the difference is {5}. Money on the account ({6}) grows in nominal terms slower than prices. You entered the rate yourself, the deposit terms may have changed."),
    ("Базовая ставка НБ РК снизилась с {} % ({}) до {} % ({}). У кредита «{}» ставка {} % годовых, вы указали её сами. Если у договора есть пересмотр ставки, можно уточнить условия в банке.",
     "ҚР ҰБ базалық мөлшерлемесі {1} %-дан ({2}) {3} %-ға ({4}) төмендеді. «{5}» несиесінің мөлшерлемесі жылдық {6} %, оны өзіңіз көрсеттіңіз. Шартта мөлшерлемені қайта қарау болса, банктен шарттарды нақтылауға болады.",
     "The NBK base rate fell from {1} % ({2}) to {3} % ({4}). The loan “{5}” has a rate of {6} % a year, which you entered yourself. If the contract allows a rate review, you can check the terms with the bank."),
]

_MONTHS_GEN = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
_MONTHS_NOM = ("январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь")
_KK = ("қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым", "шілде", "тамыз", "қыркүйек", "қазан", "қараша", "желтоқсан")
_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")

# counted nouns: (stem, kk, en one, en many)
_NOUNS = (("операци", "операция", "operation", "operations"), ("платёж", "төлем", "payment", "payments"),
          ("платеж", "төлем", "payment", "payments"), ("перевод", "аударым", "transfer", "transfers"),
          ("день|дня|дней", "күн", "day", "days"))


def _compile():
    out = []
    for ru, kk, en in T:
        parts = ru.split("{}")
        rx = "(.+?)".join(re.escape(p) for p in parts)
        if ru.endswith("{}"):  # a last piece with nothing after it takes the rest
            rx = rx[: -len("(.+?)")] + "([^;.]+)" if rx.endswith("(.+?)") else rx
        out.append((re.compile(rx, re.S), kk, en))
    return out


_RX = _compile()


def _fill(template: str, groups: tuple[str, ...]) -> str:
    return re.sub(r"\{(\d+)\}", lambda m: groups[int(m.group(1)) - 1], template)


def _words(text: str, to: str) -> str:
    """Month names, «16 января», «19-го», «N дн.», «N операций»: the pieces the evaluators insert."""
    names = _KK if to == "kk" else _EN
    if to == "en":
        text = re.sub(rf"\b(\d{{1,2}}) ({'|'.join(_MONTHS_GEN)})\b", lambda m: f"{names[_MONTHS_GEN.index(m.group(2))]} {m.group(1)}", text)
        text = re.sub(r"\b(\d{1,2})-го\b", lambda m: f"the {m.group(1)}th", text)
    else:
        text = re.sub(rf"\b(\d{{1,2}}) ({'|'.join(_MONTHS_GEN)})\b", lambda m: f"{m.group(1)} {names[_MONTHS_GEN.index(m.group(2))]}", text)
        text = re.sub(r"\b(\d{1,2})-го\b", lambda m: f"{m.group(1)}-күні", text)
    text = re.sub(rf"\b({'|'.join(_MONTHS_NOM)}) (\d{{4}})\b", lambda m: f"{names[_MONTHS_NOM.index(m.group(1))]} {m.group(2)}", text)
    text = re.sub(r"\b(\d+) дн\.", r"\1 days" if to == "en" else r"\1 күн", text)
    text = re.sub(r"\b(\d+) мес\.", r"\1 months" if to == "en" else r"\1 ай", text)
    text = re.sub(r"п\.п\.", "pp" if to == "en" else "п.т.", text)
    text = text.replace("не определена", "not determined" if to == "en" else "анықталмаған")
    for stem, kk, one, many in _NOUNS:
        rx = re.compile(rf"\b(\d+) (?:{stem}|{stem}\w*)\b")
        def noun(m, kk=kk, one=one, many=many):
            return f"{m.group(1)} {kk}" if to == "kk" else f"{m.group(1)} {one if m.group(1) == '1' else many}"

        text = rx.sub(noun, text)
    if to == "en":
        text = text.replace("дороже", "more expensive").replace("дешевле", "cheaper")
        text = text.replace("зарплата", "salary").replace("доход", "income")
    else:
        text = text.replace("дороже", "қымбат").replace("дешевле", "арзан")
        text = text.replace("зарплата", "жалақы").replace("доход", "табыс")
    return text


@lru_cache(maxsize=4096)
def _tr(text: str, to: str) -> str:
    dates: list[str] = []

    def keep(m):
        dates.append(m.group(0))
        return f"\x00{len(dates) - 1}\x00"

    done = re.sub(r"\d{2}\.\d{2}\.\d{4}|\d{2}\.\d{4}", keep, text)
    for rx, kk, en in _RX:
        def sub(m, kk=kk, en=en):
            return _fill(kk if to == "kk" else en, m.groups())
        done = rx.sub(sub, done)
    done = re.sub(r"\x00(\d+)\x00", lambda m: dates[int(m.group(1))], done)
    return _words(done, to) if done != text else text


def fact(text: str, to: str | None = None) -> str:
    """A fact or a line of «how it was calculated» in the language of the request; the Russian text where no shape fits."""
    to = to or lang.current()
    if to not in ("kk", "en") or not text:
        return text
    return _tr(text, to)
