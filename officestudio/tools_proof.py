"""Этап 5: проверка текста — орфография, канцелярит и «вода», оформление по ГОСТ."""
from __future__ import annotations

import re
import threading
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, register_tool, resource_dir
from .textio import extract_text

DOC_IN = ".docx .txt .md .odt .rtf .doc .pdf .html .htm"
_dicts: dict = {}
_lock = threading.Lock()


def dict_dir() -> Path:
    for d in (resource_dir() / "assets" / "dict", Path(__file__).resolve().parent.parent / "assets" / "dict"):
        if (d / "ru_RU.dic").exists():
            return d
    raise UserError("Словари для проверки не найдены в папке программы.")


def dictionary(lang: str):
    """Словарь Hunspell (как в LibreOffice) без интернета."""
    with _lock:
        if lang not in _dicts:
            from spylls.hunspell import Dictionary
            _dicts[lang] = Dictionary.from_files(str(dict_dir() / lang))
        return _dicts[lang]


def _user_words() -> set[str]:
    from .core import get_setting
    return {w.lower() for w in get_setting("spell_user_words", [])}


def check_words(text: str, skip_caps: bool = True) -> list[tuple[int, int, str, list[str]]]:
    """Ошибки: (начало, конец, слово, варианты). Русские слова — по русскому словарю, латиница — по английскому."""
    ru, en = dictionary("ru_RU"), dictionary("en_US")
    user = _user_words()
    out = []
    cache: dict[str, bool] = {}
    for m in re.finditer(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*|[A-Za-z]+(?:'[a-z]+)?", text):
        w = m.group(0)
        if len(w) < 3 or w.lower() in user:
            continue
        if skip_caps and (w[0].isupper() and m.start() > 0 and not re.search(r"[.!?…]\s*$", text[max(0, m.start() - 3):m.start()])
                          or w.isupper()):
            continue        # имена, названия, аббревиатуры
        key = w
        if key not in cache:
            d = en if re.match(r"[A-Za-z]", w) else ru
            ok = d.lookup(w) or d.lookup(w.lower()) or d.lookup(w.replace("ё", "е").replace("Ё", "Е"))
            if not ok and "-" in w:
                ok = all(d.lookup(p) or d.lookup(p.lower()) for p in w.split("-"))
            cache[key] = ok
        if not cache[key]:
            out.append((m.start(), m.end(), w, []))
    # подсказки — только для первых 300 ошибок (подбор вариантов небыстрый)
    sugg: dict[str, list[str]] = {}
    res = []
    for k, (a, b, w, _) in enumerate(out):
        if w not in sugg:
            d = en if re.match(r"[A-Za-z]", w) else ru
            cand = list(d.suggest(w))[:8] if k < 300 else []
            sugg[w] = sorted(cand, key=lambda c: (_cost(w.lower(), c.lower()), cand.index(c)))[:4]
        res.append((a, b, w, sugg[w]))
    return res


SOFT = [set("ао"), set("еиэя"), set("ыи"), set("ёе"), set("сз"), set("тд"), set("шщ"), set("ъь")]


def _sub(a: str, b: str) -> float:
    if a == b:
        return 0.0
    return 0.4 if any(a in g and b in g for g in SOFT) else 1.0


def _cost(a: str, b: str) -> float:
    """Расстояние между словами: частые ошибки (а/о, е/и, з/с) дешевле — «карова» ближе к «корова»."""
    prev = [float(j) for j in range(len(b) + 1)]
    for i, ca in enumerate(a, 1):
        cur = [float(i)]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + _sub(ca, cb)))
        prev = cur
    return prev[-1] + (0 if " " not in b else 0.6)


# ============================================================== стиль: канцелярит, вода, длинные фразы

STYLE_RULES = [
    (r"\bосуществл\w*", "канцелярит: «осуществлять» — лучше «делать», «проводить»"),
    (r"\bявля(ет|ют)ся\b", "канцелярит: «является» часто можно убрать или заменить на тире"),
    (r"\bданн(ый|ая|ое|ые|ого|ой|ом|ых|ым|ую)\b", "канцелярит: «данный» — лучше «этот»"),
    (r"\bв целях\b", "канцелярит: «в целях» — лучше «чтобы», «для»"),
    (r"\bв рамках\b", "канцелярит: «в рамках» — часто лишнее"),
    (r"\bимеет место\b", "канцелярит: «имеет место» — лучше «есть», «бывает»"),
    (r"\bпроизвод(ит|ят|ить|ится|ится)\b", "канцелярит: «производить» — лучше конкретный глагол"),
    (r"\bна сегодняшний день\b|\bв настоящее время\b|\bна данный момент\b", "вода: «на сегодняшний день» — лучше «сейчас»"),
    (r"\bв связи с тем,? что\b|\bввиду того,? что\b|\bвследствие того,? что\b", "канцелярит: лучше «потому что», «так как»"),
    (r"\bпутём\b|\bпутем\b", "канцелярит: «путём» — переформулируй через глагол"),
    (r"\bв случае,? если\b", "канцелярит: «в случае если» — хватит «если»"),
    (r"\bс целью\b", "канцелярит: «с целью» — лучше «чтобы»"),
    (r"\bв части\b", "канцелярит: «в части» — лучше «о», «по»"),
    (r"\bпо причине\b", "канцелярит: «по причине» — лучше «из-за»"),
    (r"\bнеобходимо отметить\b|\bследует отметить\b|\bстоит отметить\b|\bхотелось бы отметить\b",
     "вода: вводные «следует отметить» обычно можно удалить"),
    (r"\bоч(ень|ень-очень)\b", "усилитель: «очень» ослабляет текст"),
    (r"\bдостаточно\b", "вода: «достаточно» часто лишнее"),
    (r"\bпрактически\b|\bфактически\b|\bбуквально\b|\bсобственно\b|\bв принципе\b|\bкак бы\b|\bпросто\b",
     "вода: слово-паразит"),
    (r"\bабсолютно\b|\bсовершенно\b|\bкрайне\b|\bчрезвычайно\b", "усилитель: лишний"),
    (r"\bуникальн\w*\b|\bлучш(ий|ая|ее|ие)\b|\bвысококачественн\w*|\bиндивидуальн\w* подход",
     "штамп: оценка без доказательств"),
    (r"\b(был|была|было|были) (сделан|проведен|проведён|выполнен|осуществлен|принят)\w*",
     "страдательный залог: лучше «мы сделали», «провели»"),
    (r"\b\w+ени(е|я|ю|ем) \w+ени(е|я|ю|ем)\b", "цепочка отглагольных существительных — тяжело читать"),
]


def style_check(text: str) -> tuple[list[tuple[int, int, str]], dict]:
    marks = []
    low = text
    for rx, why in STYLE_RULES:
        for m in re.finditer(rx, low, re.I):
            marks.append((m.start(), m.end(), why))
    sentences = list(re.finditer(r"[^.!?…\n]+[.!?…]*", text))
    long_n = 0
    for s in sentences:
        n = len(re.findall(r"\w+", s.group(0)))
        if n > 25:
            long_n += 1
            marks.append((s.start(), s.end(), f"длинное предложение ({n} слов) — раздели на два"))
    # повторы одного слова рядом
    words = list(re.finditer(r"[А-Яа-яЁёA-Za-z]{5,}", text))
    for i, w in enumerate(words):
        base = w.group(0).lower()[:6]
        for v in words[i + 1:i + 9]:
            if v.group(0).lower()[:6] == base:
                marks.append((v.start(), v.end(), f"повтор: «{w.group(0)}» рядом"))
                break
    marks.sort()
    nwords = max(1, len(re.findall(r"\w+", text)))
    bad = len([m for m in marks if not m[2].startswith("длинное")])
    score = max(0.0, min(10.0, 10 - 50 * bad / nwords - 3 * long_n / max(1, len(sentences))))
    return marks, {"words": nwords, "sentences": len(sentences), "marks": len(marks), "long": long_n,
                   "score": round(score, 1)}


# ============================================================== отчёт в Word с подсветкой

def _report(title: str, text: str, marks: list[tuple[int, int, str]], summary: list[str], dst: Path,
            color="YELLOW") -> None:
    from docx import Document
    from docx.enum.text import WD_COLOR_INDEX
    from docx.shared import Pt, RGBColor
    doc = Document()
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(title, 1)
    for s in summary:
        doc.add_paragraph(s)
    doc.add_paragraph("─" * 40)
    hl = getattr(WD_COLOR_INDEX, color)
    notes = []
    pos = 0
    para = doc.add_paragraph()
    merged = []
    for a, b, why in sorted(marks):
        if merged and a < merged[-1][1]:
            continue
        merged.append((a, b, why))

    def put(t: str, mark: str | None = None):
        nonlocal para
        parts = t.split("\n")
        for k, part in enumerate(parts):
            if k:
                para = doc.add_paragraph()
            if part:
                r = para.add_run(part)
                if mark is not None:
                    r.font.highlight_color = hl
                    r.font.color.rgb = RGBColor(0x99, 0x1B, 0x1B)
        if mark is not None:
            notes.append(mark)
            r = para.add_run(f"[{len(notes)}]")
            r.font.superscript = True
            r.font.color.rgb = RGBColor(0x25, 0x63, 0xEB)

    for a, b, why in merged:
        put(text[pos:a])
        put(text[a:b], why)
        pos = b
    put(text[pos:])
    if notes:
        doc.add_heading("Замечания", 2)
        for i, n in enumerate(notes, 1):
            doc.add_paragraph(f"[{i}] {n}")
    doc.save(dst)


def run_spell(ctx: RunContext) -> list[str]:
    outs = []
    for f in ctx.files:
        text = re.sub(r"--- (Страница|Слайд|Лист) .*? ---\n?", "", extract_text(f, None))
        errs = check_words(text, ctx.p("skip_caps", True))
        uniq = {}
        for a, b, w, s in errs:
            uniq.setdefault(w, s)
        marks = [(a, b, f"«{w}»" + (f" → {', '.join(s)}" if s else " — нет в словаре")) for a, b, w, s in errs]
        dst = ctx.out_path(f, " (орфография)", ".docx")
        summary = [f"Слов с ошибками: {len(errs)} (разных: {len(uniq)})."] + \
                  [f"• {w} → {', '.join(s) or '?'}" for w, s in list(uniq.items())[:40]]
        if not errs:
            summary = ["Ошибок не нашлось. ✔"]
        _report(f"Орфография: {Path(f).name}", text, marks, summary, dst)
        ctx.log(f"✔ {Path(f).name}: возможных ошибок {len(errs)}" + (": " + ", ".join(list(uniq)[:10]) if uniq else ""))
        if ctx.p("fix", False) and Path(f).suffix.lower() == ".docx" and uniq:
            fixed = ctx.out_path(f, " (исправлено)", ".docx")
            n = _fix_docx(f, {w: s[0] for w, s in uniq.items() if s}, fixed)
            ctx.log(f"✔ {fixed.name}: исправлено слов {n} (первый вариант из словаря — проверь!)")
            outs.append(str(fixed))
        outs.append(str(dst))
    return outs


def _fix_docx(src: str, repl: dict[str, str], dst: Path) -> int:
    from docx import Document
    d = Document(src)
    n = 0
    rx = re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(repl, key=len, reverse=True)) + r")\b")

    def fix_par(p):
        nonlocal n
        for r in p.runs:
            new, k = rx.subn(lambda m: repl[m.group(1)], r.text)
            if k:
                r.text = new
                n += k
    for p in d.paragraphs:
        fix_par(p)
    for t in d.tables:
        for row in t.rows:
            for c in row.cells:
                for p in c.paragraphs:
                    fix_par(p)
    d.save(dst)
    return n


register_tool(Tool("spell_check", "proof", "Проверка орфографии",
                   "Находит опечатки и ошибки в Word, PDF и тексте по словарю (как в LibreOffice), без интернета. "
                   "Отчёт с подсветкой и вариантами, по желанию исправленная копия.",
                   run_spell, inputs=DOC_IN,
                   params=[Param("skip_caps", "Не трогать имена и названия (слова с большой буквы)", "bool", True),
                           Param("fix", "Сделать исправленную копию Word (первый вариант)", "bool", False)],
                   emoji="✔", keywords="орфография ошибки опечатки проверить правописание грамотность"))


def run_style(ctx: RunContext) -> list[str]:
    outs = []
    for f in ctx.files:
        text = re.sub(r"--- (Страница|Слайд|Лист) .*? ---\n?", "", extract_text(f, None))
        marks, st = style_check(text)
        dst = ctx.out_path(f, " (стиль)", ".docx")
        summary = [f"Оценка текста: {st['score']} из 10 (выше — чище).",
                   f"Слов: {st['words']}, предложений: {st['sentences']}, длинных предложений: {st['long']}, "
                   f"замечаний: {st['marks']}."]
        _report(f"Стиль: {Path(f).name}", text, marks, summary, dst, "TURQUOISE")
        ctx.log(f"✔ {Path(f).name}: оценка {st['score']}/10, замечаний {st['marks']}")
        outs.append(str(dst))
    return outs


register_tool(Tool("style_check", "proof", "Канцелярит и «вода»",
                   "Как «Главред»: находит канцелярит, штампы, слова-паразиты, длинные предложения и повторы, ставит "
                   "оценку из 10. ИИ может переписать текст чище («ИИ: сделать с текстом»).",
                   run_style, inputs=DOC_IN,
                   emoji="🧹", keywords="канцелярит вода стиль главред штампы читабельность упростить текст"))


# ============================================================== оформление по ГОСТ

GOST = {"font": "Times New Roman", "size": 14, "spacing": 1.5, "indent_cm": 1.25,
        "margins_mm": {"left": 30, "right": 15, "top": 20, "bottom": 20}}


def run_gost(ctx: RunContext) -> list[str]:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.shared import Cm, Mm, Pt
    size = int(ctx.p("size", "14").split()[0])
    right = 10 if ctx.p("right", "15 мм").startswith("10") else 15
    outs = []
    for f in ctx.files:
        d = Document(f)
        problems = []
        for i, s in enumerate(d.sections, 1):
            want = {"left": 30, "right": right, "top": 20, "bottom": 20}
            have = {"left": s.left_margin, "right": s.right_margin, "top": s.top_margin, "bottom": s.bottom_margin}
            for k, v in want.items():
                mm = round((have[k] or 0) / 36000)
                if abs(mm - v) > 1:
                    problems.append(f"Раздел {i}: поле {dict(left='левое', right='правое', top='верхнее', bottom='нижнее')[k]} "
                                    f"{mm} мм, нужно {v} мм")
            if s.page_width and abs(s.page_width / 36000 - 210) > 2:
                problems.append(f"Раздел {i}: лист не A4 ({round(s.page_width / 36000)}×{round(s.page_height / 36000)} мм)")
        body = [p for p in d.paragraphs if p.text.strip() and not p.style.name.lower().startswith(("heading", "заголов", "title"))]
        bad_font = bad_size = bad_spacing = bad_indent = bad_align = 0
        normal = d.styles["Normal"]
        for p in body:
            fonts = {r.font.name or normal.font.name for r in p.runs if r.text.strip()}
            sizes = {(r.font.size or normal.font.size) for r in p.runs if r.text.strip()}
            if fonts - {GOST["font"]}:
                bad_font += 1
            if any(sz is None or abs(sz.pt - size) > 0.1 for sz in sizes):
                bad_size += 1
            pf = p.paragraph_format
            ls = pf.line_spacing or normal.paragraph_format.line_spacing
            if not (isinstance(ls, float) and abs(ls - 1.5) < 0.05):
                bad_spacing += 1
            fi = pf.first_line_indent or normal.paragraph_format.first_line_indent
            if fi is None or abs(fi.cm - 1.25) > 0.05:
                bad_indent += 1
            al = pf.alignment if pf.alignment is not None else normal.paragraph_format.alignment
            if al != WD_ALIGN_PARAGRAPH.JUSTIFY:
                bad_align += 1
        n = max(1, len(body))
        for cnt, what in ((bad_font, f"шрифт не {GOST['font']}"), (bad_size, f"размер не {size} пт"),
                          (bad_spacing, "интервал не полуторный"), (bad_indent, "абзацный отступ не 1,25 см"),
                          (bad_align, "не выровнено по ширине")):
            if cnt:
                problems.append(f"Абзацев, где {what}: {cnt} из {n}")
        has_numbers = any("PAGE" in (s.footer._element.xml + s.header._element.xml) for s in d.sections)
        if not has_numbers:
            problems.append("Нет номеров страниц")
        ctx.log(f"📏 {Path(f).name}: " + ("оформление по ГОСТ ✔" if not problems else f"замечаний {len(problems)}"))
        for pr in problems:
            ctx.log("   • " + pr)
        if ctx.p("fix", True) and problems:
            for s in d.sections:
                if s.page_width and abs(s.page_width / 36000 - 210) > 2 and abs(s.page_width / 36000 - 297) > 2:
                    s.page_width, s.page_height = Mm(210), Mm(297)
                s.left_margin, s.right_margin, s.top_margin, s.bottom_margin = Mm(30), Mm(right), Mm(20), Mm(20)
            normal.font.name = GOST["font"]
            normal.font.size = Pt(size)
            rpr = normal.element.get_or_add_rPr()
            fonts = rpr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts")
            if fonts is not None:
                for att in ("ascii", "hAnsi", "cs", "eastAsia"):
                    fonts.set(f"{{http://schemas.openxmlformats.org/wordprocessingml/2006/main}}{att}", GOST["font"])
            for p in body:
                pf = p.paragraph_format
                pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
                pf.first_line_indent = Cm(1.25)
                pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                pf.space_before = Pt(0)
                pf.space_after = Pt(0)
                for r in p.runs:
                    r.font.name = GOST["font"]
                    r.font.size = Pt(size)
            if not has_numbers:
                _add_page_numbers(d)
            dst = ctx.out_path(f, " (по ГОСТ)", ".docx")
            d.save(dst)
            ctx.log(f"✔ Исправленная копия: {dst.name}")
            outs.append(str(dst))
    return outs


def _add_page_numbers(d) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for s in d.sections:
        p = s.footer.paragraphs[0] if s.footer.paragraphs else s.footer.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run()
        for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
            if kind:
                e = OxmlElement("w:fldChar")
                e.set(qn("w:fldCharType"), kind)
            else:
                e = OxmlElement("w:instrText")
                e.set(qn("xml:space"), "preserve")
                e.text = text
            r._r.append(e)


register_tool(Tool("gost_check", "proof", "Оформление по ГОСТ",
                   "Проверяет и исправляет оформление курсовой, диплома, реферата: поля 30/15/20/20 мм, Times New Roman "
                   "14, интервал 1,5, отступ 1,25 см, по ширине, номера страниц.",
                   run_gost, inputs=".docx",
                   params=[Param("fix", "Сделать исправленную копию", "bool", True),
                           Param("size", "Размер шрифта", "choice", "14 пт", ["14 пт", "12 пт"]),
                           Param("right", "Правое поле", "choice", "15 мм", ["15 мм", "10 мм"])],
                   emoji="📏", keywords="гост оформление курсовая диплом реферат поля шрифт times new roman интервал"))
