"""Этап 5: языки — перевод документа с сохранением оформления и транслитерация."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, register_tool

LANGS = ["Английский", "Русский", "Белорусский", "Украинский", "Немецкий", "Французский", "Испанский", "Итальянский",
         "Польский", "Китайский", "Турецкий", "Казахский"]
LANG_CODE = {"Английский": "en", "Русский": "ru", "Белорусский": "be", "Украинский": "uk", "Немецкий": "de",
             "Французский": "fr", "Испанский": "es", "Итальянский": "it", "Польский": "pl", "Китайский": "zh",
             "Турецкий": "tr", "Казахский": "kk"}


def translate_batch(texts: list[str], lang: str, ctx: RunContext | None = None) -> list[str]:
    """Переводит пачку абзацев за один запрос: ИИ видит соседние абзацы и держит единые термины."""
    from . import ai
    if not ai.is_configured():
        raise UserError("Для перевода нужен ИИ: встроенный или облачный (Настройки → ИИ).")
    sysmsg = (f"Ты профессиональный переводчик. Переведи каждый элемент JSON-массива на {lang.lower().replace('ий', 'ий язык')}. "
              "Сохрани смысл, числа, имена, ссылки и знаки форматирования. Ничего не добавляй и не объединяй. "
              'Ответ строго JSON: {"t": ["перевод 1", "перевод 2", ...]} — столько же элементов, в том же порядке.')
    try:
        res = ai.ask_json(sysmsg, json.dumps(texts, ensure_ascii=False))
        out = res.get("t") if isinstance(res, dict) else res
        if isinstance(out, list) and len(out) == len(texts):
            return [str(x) for x in out]
    except Exception:
        pass
    # запасной путь: по одному абзацу
    out = []
    for t in texts:
        if ctx and ctx.cancel_event.is_set():
            raise UserError("Остановлено.")
        out.append(ai.chat([{"role": "user", "content": t}],
                           system=f"Переведи текст на {lang.lower()}. Выдай только перевод, без пояснений.",
                           max_tokens=1500).strip())
    return out


def _chunks(items: list, max_chars: int = 1800, max_n: int = 12):
    cur, size = [], 0
    for it in items:
        n = len(it[1])
        if cur and (size + n > max_chars or len(cur) >= max_n):
            yield cur
            cur, size = [], 0
        cur.append(it)
        size += n
    if cur:
        yield cur


def _set_par_text(par, text: str) -> None:
    """Новый текст в абзац: оформление первого куска (шрифт, жирный, цвет) сохраняется, стиль абзаца — тоже."""
    runs = [r for r in par.runs if r.text]
    if not runs:
        par.add_run(text)
        return
    runs[0].text = text
    for r in runs[1:]:
        r.text = ""


def translate_docx(src: str, dst: Path, lang: str, ctx: RunContext) -> int:
    from docx import Document
    d = Document(src)
    pars = []
    for p in d.paragraphs:
        if re.search(r"[^\W\d_]", p.text):
            pars.append(p)
    for t in d.tables:
        for row in t.rows:
            seen = set()
            for c in row.cells:
                if id(c._tc) in seen:
                    continue
                seen.add(id(c._tc))
                pars += [p for p in c.paragraphs if re.search(r"[^\W\d_]", p.text)]
    for s in d.sections:
        for part in (s.header, s.footer):
            pars += [p for p in part.paragraphs if re.search(r"\w", p.text)]
    items = list(enumerate(p.text for p in pars))
    done = 0
    for chunk in _chunks(items):
        ctx.progress(done, len(items))
        tr = translate_batch([t for _, t in chunk], lang, ctx)
        for (i, _), new in zip(chunk, tr):
            _set_par_text(pars[i], new)
        done += len(chunk)
        ctx.log(f"Переведено абзацев: {done} из {len(items)}")
    d.save(dst)
    return len(items)


def translate_pptx(src: str, dst: Path, lang: str, ctx: RunContext) -> int:
    from pptx import Presentation
    prs = Presentation(src)
    pars = []
    for slide in prs.slides:
        for sh in slide.shapes:
            if sh.has_text_frame:
                pars += [p for p in sh.text_frame.paragraphs if re.search(r"\w", "".join(r.text for r in p.runs))]
            if getattr(sh, "has_table", False) and sh.has_table:
                for row in sh.table.rows:
                    for c in row.cells:
                        pars += [p for p in c.text_frame.paragraphs if re.search(r"\w", "".join(r.text for r in p.runs))]
    items = list(enumerate("".join(r.text for r in p.runs) for p in pars))
    done = 0
    for chunk in _chunks(items):
        ctx.progress(done, len(items))
        tr = translate_batch([t for _, t in chunk], lang, ctx)
        for (i, _), new in zip(chunk, tr):
            runs = [r for r in pars[i].runs if r.text]
            if runs:
                runs[0].text = new
                for r in runs[1:]:
                    r.text = ""
        done += len(chunk)
        ctx.log(f"Переведено строк: {done} из {len(items)}")
    prs.save(dst)
    return len(items)


def translate_xlsx(src: str, dst: Path, lang: str, ctx: RunContext) -> int:
    from openpyxl import load_workbook
    wb = load_workbook(src)
    cells = [c for ws in wb.worksheets for row in ws.iter_rows() for c in row
             if isinstance(c.value, str) and not c.value.startswith("=") and re.search(r"[^\W\d_]", c.value)]
    items = list(enumerate(c.value for c in cells))
    done = 0
    for chunk in _chunks(items):
        ctx.progress(done, len(items))
        tr = translate_batch([t for _, t in chunk], lang, ctx)
        for (i, _), new in zip(chunk, tr):
            cells[i].value = new
        done += len(chunk)
    wb.save(dst)
    return len(items)


def run_translate(ctx: RunContext) -> list[str]:
    lang = ctx.p("lang", "Английский")
    code = LANG_CODE.get(lang, "en")
    outs = []
    for f in ctx.files:
        ext = Path(f).suffix.lower()
        dst = ctx.out_path(f, f" ({code})", ext if ext in (".docx", ".pptx", ".xlsx", ".txt", ".md") else ".docx")
        ctx.log(f"🌐 {Path(f).name} → {lang}…")
        if ext == ".docx":
            n = translate_docx(f, dst, lang, ctx)
        elif ext == ".pptx":
            n = translate_pptx(f, dst, lang, ctx)
        elif ext == ".xlsx":
            n = translate_xlsx(f, dst, lang, ctx)
        else:
            from .textio import extract_text
            text = re.sub(r"--- (Страница|Слайд|Лист) .*? ---\n?", "", extract_text(f, None))
            paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
            items = list(enumerate(paras))
            res = [""] * len(paras)
            done = 0
            for chunk in _chunks(items):
                ctx.progress(done, len(items))
                for (i, _), new in zip(chunk, translate_batch([t for _, t in chunk], lang, ctx)):
                    res[i] = new
                done += len(chunk)
            n = len(paras)
            if dst.suffix == ".docx":
                from docx import Document
                d = Document()
                for p in res:
                    d.add_paragraph(p)
                d.save(dst)
            else:
                dst.write_text("\n\n".join(res), "utf-8")
        ctx.log(f"✔ {dst.name}: переведено частей {n}, оформление сохранено")
        outs.append(str(dst))
    return outs


register_tool(Tool("doc_translate", "lang", "Перевести документ",
                   "Переводит Word, PowerPoint, Excel, PDF и текст на другой язык, сохраняя оформление: заголовки, "
                   "таблицы, шрифты, слайды. Работает со встроенным ИИ.",
                   run_translate, inputs=".docx .pptx .xlsx .txt .md .pdf .odt .rtf .doc .html .htm",
                   params=[Param("lang", "На какой язык", "choice", "Английский", LANGS)],
                   emoji="🌐", keywords="перевести документ перевод на английский translate язык"))


# ============================================================== транслитерация

GOST_779 = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                    ["a", "b", "v", "g", "d", "e", "yo", "zh", "z", "i", "j", "k", "l", "m", "n", "o", "p", "r", "s",
                     "t", "u", "f", "x", "cz", "ch", "sh", "shh", "``", "y`", "`", "e`", "yu", "ya"]))
ICAO = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t",
                 "u", "f", "kh", "ts", "ch", "sh", "shch", "ie", "y", "", "e", "iu", "ia"]))
SIMPLE = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                  ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t",
                   "u", "f", "kh", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"]))
BY_EXTRA = {"і": "i", "ў": "u", "ґ": "g", "є": "ye", "ї": "yi"}
SYSTEMS = {"Как в загранпаспорте (ICAO)": ICAO, "Простая (для ссылок и имён файлов)": SIMPLE, "ГОСТ 7.79-2000 (Б)": GOST_779}
BACK = {"shch": "щ", "sch": "щ", "zh": "ж", "kh": "х", "ts": "ц", "ch": "ч", "sh": "ш", "yu": "ю", "ya": "я",
        "yo": "ё", "iu": "ю", "ia": "я", "ye": "е", "a": "а", "b": "б", "v": "в", "g": "г", "d": "д", "e": "е",
        "z": "з", "i": "и", "y": "ы", "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "r": "р", "s": "с",
        "t": "т", "u": "у", "f": "ф", "h": "х", "c": "к", "j": "й", "w": "в", "x": "кс", "q": "к"}


def translit(text: str, system: str = "Как в загранпаспорте (ICAO)") -> str:
    table = {**SYSTEMS.get(system, ICAO), **BY_EXTRA}
    out = []
    for i, ch in enumerate(text):
        low = ch.lower()
        t = table.get(low)
        if t is None:
            out.append(ch)
            continue
        if ch != low and t:
            nxt = text[i + 1] if i + 1 < len(text) else ""
            t = t.upper() if (nxt.isupper() or (not nxt.isalpha() and i > 0 and text[i - 1].isupper())) else t.capitalize()
        out.append(t)
    return "".join(out)


def detranslit(text: str) -> str:
    keys = sorted(BACK, key=len, reverse=True)
    rx = re.compile("|".join(keys), re.I)

    def rep(m):
        s = m.group(0)
        r = BACK[s.lower()]
        return r.upper() if s.isupper() and len(s) > 1 else (r.capitalize() if s[0].isupper() else r)
    return rx.sub(rep, text)


def run_translit(ctx: RunContext) -> list[str]:
    system = ctx.p("system", "Как в загранпаспорте (ICAO)")
    back = ctx.p("direction", "Кириллица → латиница") != "Кириллица → латиница"
    fn = detranslit if back else (lambda s: translit(s, system))
    outs = []
    text = (ctx.p("text", "") or "").strip()
    if text:
        res = fn(text)
        ctx.log("Результат:\n" + res)
        dst = ctx.out_path(None, "", ".txt", stem="Транслит")
        dst.write_text(res, "utf-8")
        outs.append(str(dst))
    for f in ctx.files:
        ext = Path(f).suffix.lower()
        if ext == ".docx":
            from docx import Document
            d = Document(f)
            for p in d.paragraphs:
                for r in p.runs:
                    r.text = fn(r.text)
            for t in d.tables:
                for row in t.rows:
                    for c in row.cells:
                        for p in c.paragraphs:
                            for r in p.runs:
                                r.text = fn(r.text)
            dst = ctx.out_path(f, " (транслит)", ".docx")
            d.save(dst)
        else:
            from .textio import extract_text
            dst = ctx.out_path(f, " (транслит)", ".txt")
            dst.write_text(fn(extract_text(f, None)), "utf-8")
        outs.append(str(dst))
        ctx.log(f"✔ {dst.name}")
    if not text and not ctx.files:
        raise UserError("Впиши текст или добавь файл.")
    return outs


register_tool(Tool("translit", "lang", "Транслитерация",
                   "Кириллица латиницей: как в загранпаспорте, по ГОСТ или для ссылок — и обратно. Текст или документ.",
                   run_translit, inputs=".docx .txt .md", needs_files=False,
                   params=[Param("text", "Текст (если без файла)", "multiline", ""),
                           Param("system", "Как писать", "choice", "Как в загранпаспорте (ICAO)", list(SYSTEMS)),
                           Param("direction", "Направление", "choice", "Кириллица → латиница",
                                 ["Кириллица → латиница", "Латиница → кириллица"])],
                   emoji="🔤", keywords="транслит латиница загранпаспорт имя латиницей транслитерация"))
