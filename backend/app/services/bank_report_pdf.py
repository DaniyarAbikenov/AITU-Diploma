"""The bank report as a PDF file: the same document the site shows (frontend/src/shared/lib/bank-report.ts), made on the
server so the Telegram bot can send it. Only the sections the person picked; raw operations never get here.

DejaVu Sans is bundled (app/assets/fonts, free licence): the standard PDF fonts have neither Cyrillic nor the tenge sign."""
import io
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
REGULAR, BOLD = "DejaVuSans", "DejaVuSans-Bold"

MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
SECTIONS = {"resilience": "Финансовая устойчивость", "income": "Доходы", "obligations": "Обязательства", "capital": "Капитал"}
INCOME_KIND = {"salary": "Зарплата", "family_help": "Помощь родственников", "rental": "Аренда", "alimony": "Алименты",
               "other": "Другое"}
OBLIGATION_KIND = {"credit": "Кредит", "installment": "Рассрочка", "rent": "Аренда", "subscription": "Подписка",
                   "utility": "Коммунальные услуги", "tax": "Налоги", "education": "Образование и садик",
                   "savings": "Пополнение накоплений", "alimony": "Алименты", "private": "Долг человеку, без графика"}
ASSET_KIND = {"property": "Недвижимость", "vehicle": "Автомобиль", "other": "Другое"}
NONE = "нет данных"
DISCLAIMER = "Оценка устойчивости посчитана на дату отчёта."


def _fonts() -> None:
    if REGULAR not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(REGULAR, str(FONTS / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont(BOLD, str(FONTS / "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFontFamily(REGULAR, normal=REGULAR, bold=BOLD)


def money(v) -> str:
    return NONE if v is None else f"{round(v):,}".replace(",", " ") + " ₸"


def day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def render(r: dict) -> bytes:
    """`r` is the answer of `capital_report.bank_report`."""
    _fonts()
    base = ParagraphStyle("base", fontName=REGULAR, fontSize=9.5, leading=13)
    note = ParagraphStyle("note", parent=base, textColor=colors.grey)
    h1 = ParagraphStyle("h1", parent=base, fontName=BOLD, fontSize=16, leading=20, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=base, fontName=BOLD, fontSize=12, leading=16, spaceBefore=14, spaceAfter=4)
    cell = ParagraphStyle("cell", parent=base, fontSize=9, leading=12)
    right = ParagraphStyle("right", parent=cell, alignment=2)
    p = lambda text, style=base: Paragraph(escape(str(text)), style)  # noqa: E731

    def table(head: list[str], rows: list[list[str]]):
        if not rows:
            return p("Нет подтверждённых записей.", note)
        data = [[Paragraph(f"<b>{escape(h)}</b>", right if i else cell) for i, h in enumerate(head)]]
        data += [[Paragraph(escape(str(c)), right if i else cell) for i, c in enumerate(row)] for row in rows]
        t = Table(data, colWidths=None, repeatRows=1)
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def total(label: str, value: str):
        t = Table([[Paragraph(escape(label), cell), Paragraph(f"<b>{escape(value)}</b>", right)]])
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                               ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        return t

    out = [p(f"Финансовый отчёт: {r['name']}", h1),
           p(f"на {day(r['asOf'])} · Сформирован {day(r['generatedOn'])}", note),
           p(f"Остатки по счетам известны на {day(r['dataThrough'])}." if r.get("dataThrough")
             else "Дата остатков по счетам неизвестна.", note)]
    if "resilience" in r:
        out.append(p(SECTIONS["resilience"], h2))
        x = r["resilience"]
        if x is None:
            out.append(p("Для оценки устойчивости пока мало данных.", note))
        else:
            out += [total("Индекс устойчивости", f"{round(x['score'])} / 100"),
                    *([total("Шанс минуса за 90 дней" + (", по тратам" if x.get("pShortfallPlan") is not None else ""),
                             f"{round(x['pShortfall'] * 100)} %")] if x.get("pShortfall") is not None else []),
                    *([total("Шанс минуса за 90 дней, по плану", f"{round(x['pShortfallPlan'] * 100)} %")]
                      if x.get("pShortfallPlan") is not None else []),
                    total("Запас в месяцах", f"{x['runwayMonths']:g}"),
                    table(["", ""], [[c["name"], c["value"]] for c in x["components"]]), p(DISCLAIMER, note)]
    if r.get("income") is not None:
        i = r["income"]
        out += [p(SECTIONS["income"], h2),
                table(["Тип дохода", "Сумма", ""],
                      [[f"{x['name']} · {INCOME_KIND.get(x['kind'], x['kind'])}",
                        f"{money(x['amountMin'])} – {money(x['amountMax'])}" if x["amountMin"] is not None and x["amountMax"] is not None
                        else money(x["amount"]), f"{round(x['dayOfMonth'])}-го числа"] for x in i["items"]]),
                total("Доход в месяц", money(i["monthly"])), total("Осторожно (нижняя граница)", money(i["monthlyLow"]))]
    if r.get("obligations") is not None:
        o = r["obligations"]
        out += [p(SECTIONS["obligations"], h2),
                table(["", "Платежи в месяц", "Остаток долга"],
                      [[f"{x['name']} · {OBLIGATION_KIND.get(x['kind'], x['kind'])}", money(x["amount"]), money(x["debtLeft"])]
                       for x in o["items"]]),
                total("Платежи в месяц", money(o["monthly"])), total("Остаток долга", money(o["debtLeft"]))]
    if r.get("capital") is not None:
        c = r["capital"]
        liens = lambda a: f" (залог, долг {money(a['debt'])})" if a.get("encumbered") and a.get("debt") else ""  # noqa: E731
        out += [p(SECTIONS["capital"], h2),
                table(["Деньги на счетах", "", ""],
                      [[f"{a['bank']} · {a['name']}", money(a["balance"]), day(a["asOf"]) if a.get("asOf") else NONE]
                       for a in c["accounts"]]),
                Spacer(1, 4),
                table(["Имущество", "Оценка, ₸", "Дата оценки"],
                      [[f"{a['name']} · {ASSET_KIND.get(a['kind'], a['kind'])}{liens(a)}", money(a["value"]), day(a["valuedOn"])]
                       for a in c["assets"]]),
                total("Деньги на счетах", money(c["accountsTotal"])), total("Имущество", money(c["assetsTotal"])),
                total("Обременения", money(c["liens"])), total("Капитал", money(c["total"]))]
    out += [Spacer(1, 10), p(DISCLAIMER, note)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                      title=f"Финансовый отчёт: {r['name']}", author="Baiyz").build(out)
    return buf.getvalue()
