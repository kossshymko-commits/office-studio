"""Этап 4: сравнение и проверка документов, «Данные плюс» (таблицы, CSV/JSON/XML, таблицы с сайтов)."""
from __future__ import annotations

import csv
import difflib
import io
import json
import re
from collections import Counter
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, register_tool, unique_path
from .textio import extract_text, read_text_file

DOC_IN = ".docx .docm .doc .odt .rtf .pdf .txt .md .html .htm .pptx"
TABLE_IN = ".xlsx .xlsm .xls .ods .csv .tsv .json .xml"


# ============================================================== чтение/запись таблиц

def _num(v):
    if v is None or isinstance(v, (int, float)):
        return v
    s = str(v).strip()
    t = s.replace("\u00a0", "").replace(" ", "")
    if re.fullmatch(r"-?\d+([.,]\d+)?", t):
        t = t.replace(",", ".")
        try:
            return float(t) if "." in t else int(t)
        except ValueError:
            pass
    return s


def read_tables(path: str) -> list[tuple[str, list[list]]]:
    """Все листы файла: [(имя листа, строки)]. CSV/JSON/XML — один лист."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in (".csv", ".tsv", ".txt"):
        text = read_text_file(path)
        try:
            dialect = csv.Sniffer().sniff(text[:5000], delimiters=",;\t|")
            delim = dialect.delimiter
        except csv.Error:
            delim = "\t" if ext == ".tsv" else (";" if text.count(";") > text.count(",") else ",")
        rows = [list(r) for r in csv.reader(io.StringIO(text), delimiter=delim)]
        return [(p.stem[:31], [[_num(v) for v in r] for r in rows])]
    if ext == ".json":
        data = json.loads(read_text_file(path))
        if isinstance(data, dict):
            lists = [(k, v) for k, v in data.items() if isinstance(v, list)]
            if lists:
                return [(str(k)[:31], _records_to_rows(v)) for k, v in lists]
            data = [data]
        return [(p.stem[:31], _records_to_rows(data))]
    if ext == ".xml":
        from xml.etree import ElementTree as ET
        root = ET.fromstring(read_text_file(path).encode("utf-8"))
        recs = []
        # записи — самые частые повторяющиеся дочерние элементы
        kids = list(root)
        if len(kids) == 1 and len(list(kids[0])) > 1:
            kids = list(kids[0])
        for el in kids:
            rec = dict(el.attrib)
            for ch in el:
                rec[ch.tag.split("}")[-1]] = (ch.text or "").strip()
            if not rec and (el.text or "").strip():
                rec[el.tag] = el.text.strip()
            recs.append(rec)
        return [(p.stem[:31], _records_to_rows(recs))]
    if ext in (".xls", ".ods"):
        import tempfile
        from .office_engine import convert_any
        td = Path(tempfile.mkdtemp())
        dst = td / "t.xlsx"
        convert_any(path, "xlsx", dst)
        return read_tables(str(dst))
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        while rows and not any(v not in (None, "") for v in rows[-1]):
            rows.pop()
        out.append((ws.title, rows))
    wb.close()
    return out


def _records_to_rows(recs: list) -> list[list]:
    if not recs:
        return []
    if not isinstance(recs[0], dict):
        return [["значение"]] + [[_flat(v)] for v in recs]
    keys: list[str] = []
    for r in recs:
        for k in (r or {}):
            if k not in keys:
                keys.append(k)
    return [keys] + [[_num(_flat((r or {}).get(k))) for k in keys] for r in recs]


def _flat(v):
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return v


def write_xlsx(sheets: list[tuple[str, list[list]]], dst: Path, header: bool = True) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    used = set()
    for name, rows in sheets:
        nm = re.sub(r"[\[\]\*\?/\\:]", "_", str(name or "Лист"))[:31] or "Лист"
        base, i = nm, 2
        while nm.lower() in used:
            nm = f"{base[:28]}_{i}"
            i += 1
        used.add(nm.lower())
        ws = wb.create_sheet(nm)
        for r in rows:
            ws.append([("" if v is None else v) for v in r])
        if header and rows:
            for c in ws[1]:
                c.font = Font(bold=True)
                c.fill = PatternFill("solid", fgColor="E0E7FF")
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
        for col in range(1, ws.max_column + 1):
            letter = get_column_letter(col)
            width = max((len(str(c.value)) for c in ws[letter][:300] if c.value is not None), default=8)
            ws.column_dimensions[letter].width = min(60, max(8, width + 2))
    if not wb.worksheets:
        wb.create_sheet("Лист1")
    wb.save(dst)
    return dst


# ============================================================== сравнение документов

def _words(text: str) -> list[str]:
    return re.findall(r"\w+[\w\-’']*|[^\w\s]", text)


def run_compare_docs(ctx: RunContext) -> list[str]:
    if len(ctx.files) != 2:
        raise UserError("Добавь ровно два файла: старую и новую версию.")
    a_path, b_path = ctx.files
    a_txt = extract_text(a_path, None)
    b_txt = extract_text(b_path, None)
    a_txt = re.sub(r"--- Страница \d+ ---\n", "", a_txt)
    b_txt = re.sub(r"--- Страница \d+ ---\n", "", b_txt)
    by_lines = ctx.p("mode", "По словам") == "По абзацам"
    if ctx.p("ignore_case", False):
        a_cmp, b_cmp = a_txt.lower(), b_txt.lower()
    else:
        a_cmp, b_cmp = a_txt, b_txt
    if by_lines:
        A = [l for l in a_txt.splitlines() if l.strip()]
        B = [l for l in b_txt.splitlines() if l.strip()]
        Ac = [l.strip() for l in (a_cmp.splitlines()) if l.strip()]
        Bc = [l.strip() for l in (b_cmp.splitlines()) if l.strip()]
        sep = "\n"
    else:
        tok = lambda s: re.findall(r"\s+|\w+|[^\w\s]", s)
        A, B = tok(a_txt), tok(b_txt)
        Ac, Bc = tok(a_cmp), tok(b_cmp)
        if ctx.p("ignore_spaces", True):
            Ac = [" " if t.isspace() else t for t in Ac]
            Bc = [" " if t.isspace() else t for t in Bc]
        sep = ""
    sm = difflib.SequenceMatcher(None, Ac, Bc, autojunk=False)
    from docx import Document
    from docx.enum.text import WD_COLOR_INDEX
    from docx.shared import Pt, RGBColor
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading("Сравнение документов", 1)
    p = doc.add_paragraph()
    p.add_run("Было: ").bold = True
    p.add_run(Path(a_path).name)
    p = doc.add_paragraph()
    p.add_run("Стало: ").bold = True
    p.add_run(Path(b_path).name)
    added = removed = changed = 0
    ops = sm.get_opcodes()
    for tag, i1, i2, j1, j2 in ops:
        if tag == "replace":
            changed += 1
        elif tag == "insert":
            added += 1
        elif tag == "delete":
            removed += 1
    ratio = sm.ratio() * 100
    doc.add_paragraph(f"Совпадает: {ratio:.1f}%.  Изменено мест: {changed}, добавлено: {added}, удалено: {removed}.")
    leg = doc.add_paragraph()
    r = leg.add_run("зелёным — добавлено")
    r.font.color.rgb = RGBColor(0x15, 0x80, 0x3D)
    r.underline = True
    leg.add_run(",  ")
    r = leg.add_run("красным зачёркнуто — удалено")
    r.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)
    r.font.strike = True
    doc.add_paragraph("─" * 40)
    only_changes = ctx.p("only_changes", False)
    para = doc.add_paragraph()

    def emit(text: str, kind: str):
        nonlocal para
        parts = text.split("\n")
        for k, part in enumerate(parts):
            if k > 0:
                para = doc.add_paragraph()
            if not part:
                continue
            run = para.add_run(part)
            if kind == "+":
                run.font.color.rgb = RGBColor(0x15, 0x80, 0x3D)
                run.underline = True
                run.font.highlight_color = WD_COLOR_INDEX.BRIGHT_GREEN if ctx.p("highlight", True) else None
            elif kind == "-":
                run.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)
                run.font.strike = True

    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            seg = sep.join(B[j1:j2])
            if only_changes:
                seg = (seg[:60] + " … " + seg[-60:]) if len(seg) > 160 else seg
                seg = seg.replace("\n", " ")
            emit(seg + (sep if by_lines else ""), "=")
        else:
            if i2 > i1:
                emit(sep.join(A[i1:i2]) + (sep if by_lines else ""), "-")
            if j2 > j1:
                emit(sep.join(B[j1:j2]) + (sep if by_lines else ""), "+")
    dst = ctx.out_path(b_path, " (сравнение)", ".docx")
    doc.save(dst)
    ctx.log(f"Совпадает {ratio:.1f}%. Изменено: {changed}, добавлено: {added}, удалено: {removed}.")
    return [str(dst)]


register_tool(Tool("compare_docs", "compare", "Сравнить два документа",
                   "Показывает, что изменилось между версиями Word, PDF или текста: добавленное зелёным, удалённое "
                   "красным зачёркнутым. Отчёт в Word.",
                   run_compare_docs, inputs=DOC_IN, multi=True,
                   params=[Param("mode", "Сравнивать", "choice", "По словам", ["По словам", "По абзацам"]),
                           Param("ignore_case", "Не различать большие и маленькие буквы", "bool", False),
                           Param("ignore_spaces", "Не обращать внимания на лишние пробелы", "bool", True),
                           Param("highlight", "Подсвечивать добавленное маркером", "bool", True),
                           Param("only_changes", "Сокращать неизменённые куски", "bool", False)],
                   emoji="⚖", keywords="сравнить версии разница изменения договор документы отличия"))


def run_compare_sheets(ctx: RunContext) -> list[str]:
    if len(ctx.files) != 2:
        raise UserError("Добавь ровно две таблицы: старую и новую.")
    a, b = ctx.files
    A, B = dict(read_tables(a)), dict(read_tables(b))
    key_col = (ctx.p("key", "") or "").strip()
    from openpyxl import load_workbook, Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill
    changed_fill = PatternFill("solid", fgColor="FEF08A")
    add_fill = PatternFill("solid", fgColor="BBF7D0")
    del_fill = PatternFill("solid", fgColor="FECACA")
    out = Workbook()
    out.remove(out.active)
    summary = out.create_sheet("Итог")
    summary.append(["Лист", "Изменённых ячеек", "Новых строк", "Удалённых строк"])
    for c in summary[1]:
        c.font = Font(bold=True)
    changes = out.create_sheet("Все изменения")
    changes.append(["Лист", "Ячейка / строка", "Было", "Стало"])
    for c in changes[1]:
        c.font = Font(bold=True)
    total = 0
    for name in list(B) + [n for n in A if n not in B]:
        ra, rb = A.get(name, []), B.get(name, [])
        ws = out.create_sheet(("≠ " + name)[:31])
        n_ch = n_add = n_del = 0
        if key_col and ra and rb and key_col in [str(x) for x in ra[0]] and key_col in [str(x) for x in rb[0]]:
            ka = [str(x) for x in ra[0]].index(key_col)
            kb = [str(x) for x in rb[0]].index(key_col)
            hdr = rb[0]
            ws.append(list(hdr))
            amap = {str(r[ka]): r for r in ra[1:] if len(r) > ka and r[ka] not in (None, "")}
            seen = set()
            for r in rb[1:]:
                if len(r) <= kb or r[kb] in (None, ""):
                    if any(v not in (None, "") for v in r):
                        ws.append(list(r))
                    continue
                k = str(r[kb])
                seen.add(k)
                ws.append(list(r))
                row = ws.max_row
                if k not in amap:
                    n_add += 1
                    for c in ws[row]:
                        c.fill = add_fill
                    changes.append([name, f"строка «{k}»", "", "новая строка"])
                    continue
                old = amap[k]
                ha = [str(x) for x in ra[0]]
                for ci, h in enumerate(hdr):
                    nv = r[ci] if ci < len(r) else None
                    oi = ha.index(str(h)) if str(h) in ha else None
                    ov = old[oi] if oi is not None and oi < len(old) else None
                    if _norm(nv) != _norm(ov):
                        n_ch += 1
                        cell = ws.cell(row, ci + 1)
                        cell.fill = changed_fill
                        cell.comment = Comment(f"Было: {ov}", "Office Studio")
                        changes.append([name, f"«{k}» / {h}", ov, nv])
            for k, r in amap.items():
                if k not in seen:
                    n_del += 1
                    ws.append(list(r))
                    for c in ws[ws.max_row]:
                        c.fill = del_fill
                        c.font = Font(strike=True)
                    changes.append([name, f"строка «{k}»", "удалена", ""])
        else:
            rows = max(len(ra), len(rb))
            for i in range(rows):
                r_new = rb[i] if i < len(rb) else None
                r_old = ra[i] if i < len(ra) else None
                if r_new is None:
                    ws.append(list(r_old))
                    n_del += 1
                    for c in ws[ws.max_row]:
                        c.fill = del_fill
                        c.font = Font(strike=True)
                    changes.append([name, f"строка {i + 1}", "удалена", ""])
                    continue
                ws.append(list(r_new))
                if r_old is None:
                    n_add += 1
                    for c in ws[ws.max_row]:
                        c.fill = add_fill
                    changes.append([name, f"строка {i + 1}", "", "новая строка"])
                    continue
                for ci in range(max(len(r_new), len(r_old))):
                    nv = r_new[ci] if ci < len(r_new) else None
                    ov = r_old[ci] if ci < len(r_old) else None
                    if _norm(nv) != _norm(ov):
                        n_ch += 1
                        cell = ws.cell(ws.max_row, ci + 1)
                        cell.fill = changed_fill
                        cell.comment = Comment(f"Было: {ov}", "Office Studio")
                        from openpyxl.utils import get_column_letter
                        changes.append([name, f"{get_column_letter(ci + 1)}{i + 1}", ov, nv])
        summary.append([name, n_ch, n_add, n_del])
        total += n_ch + n_add + n_del
        if n_ch + n_add + n_del == 0:
            out.remove(ws)
    for w in (summary, changes):
        for col in "ABCD":
            w.column_dimensions[col].width = 26
    dst = ctx.out_path(b, " (сравнение)", ".xlsx")
    out.save(dst)
    ctx.log("Отличий нет." if total == 0 else f"Отличий: {total}. Изменённые ячейки жёлтые (в примечании — как было), "
                                                 f"новые строки зелёные, удалённые красные.")
    return [str(dst)]


def _norm(v):
    if v is None:
        return ""
    v = _num(v) if isinstance(v, str) else v
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


register_tool(Tool("compare_sheets", "compare", "Сравнить две таблицы",
                   "Находит различия между версиями Excel или CSV: изменённые ячейки, новые и удалённые строки. "
                   "Можно сравнивать по ключу (например, по артикулу), даже если строки переставлены.",
                   run_compare_sheets, inputs=TABLE_IN,
                   params=[Param("key", "Сравнивать строки по столбцу (заголовок, пусто — по номеру строки)", "text", "")],
                   emoji="🔀", keywords="сравнить таблицы эксель разница версии изменения прайс"))


# ============================================================== подсчёт и проверка текста

STOP = set("и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее её мне было вот "
           "от меня еще ещё нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь "
           "опять уж вам ведь там потом себя ничего ей может они тут где есть надо ней для мы тебя их чем была сам "
           "чтоб без будто чего раз тоже себе под будет ж тогда кто этот того потому этого какой совсем ним здесь "
           "этом один почти мой тем чтобы нее сейчас были куда зачем всех никогда можно при наконец два об другой "
           "хоть после над больше тот через эти нас про всего них какая много разве три эту моя впрочем хорошо "
           "свою этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю между это the a an of "
           "to and in is for on with as by at".split())


def text_stats(text: str) -> dict:
    words = re.findall(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", text)
    sentences = [s for s in re.split(r"(?<=[.!?…])\s+", text) if re.search(r"\w", s)]
    chars = len(text)
    no_spaces = len(re.sub(r"\s", "", text))
    paras = [p for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    long_words = sum(1 for w in words if len(w) >= 7)
    avg_sent = len(words) / max(1, len(sentences))
    syll = sum(len(re.findall(r"[аеёиоуыэюяaeiouy]", w.lower())) for w in words)
    # индекс читаемости Флеша для русского (Оборнева)
    flesch = 206.835 - 1.52 * avg_sent - 65.14 * (syll / max(1, len(words)))
    top = Counter(w.lower() for w in words if w.lower() not in STOP and len(w) > 2).most_common(25)
    return {"Символов": chars, "Символов без пробелов": no_spaces, "Слов": len(words),
            "Предложений": len(sentences), "Абзацев": len(paras),
            "Страниц A4 (1800 знаков)": round(chars / 1800, 1),
            "Авторских листов (40 000 знаков)": round(chars / 40000, 2),
            "Чтение про себя, мин": round(len(words) / 180, 1),
            "Чтение вслух / озвучка, мин": round(len(words) / 130, 1),
            "Слов в предложении (в среднем)": round(avg_sent, 1),
            "Длинных слов (7+ букв), %": round(100 * long_words / max(1, len(words)), 1),
            "Читаемость (0–100, выше — проще)": round(max(0, min(100, flesch)), 1),
            "_top": top}


def run_text_stats(ctx: RunContext) -> list[str]:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Подсчёт"
    keys = None
    tops = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        st = text_stats(extract_text(f, None))
        tops.append((Path(f).name, st.pop("_top")))
        if keys is None:
            keys = list(st)
            ws.append(["Файл"] + keys)
            for c in ws[1]:
                c.font = Font(bold=True)
        ws.append([Path(f).name] + [st[k] for k in keys])
        ctx.log(f"📄 {Path(f).name}: слов {st['Слов']}, знаков {st['Символов']}, "
                f"≈ {st['Страниц A4 (1800 знаков)']} стр. A4, чтение {st['Чтение про себя, мин']} мин, "
                f"озвучка ≈ {st['Чтение вслух / озвучка, мин']} мин")
    ws.column_dimensions["A"].width = 36
    tw = wb.create_sheet("Частые слова")
    for fname, top in tops:
        tw.append([fname])
        tw.cell(tw.max_row, 1).font = Font(bold=True)
        for w, n in top:
            tw.append([w, n])
        tw.append([])
    if not ctx.p("report", True):
        return []
    dst = ctx.out_path(ctx.files[0], " (подсчёт)", ".xlsx")
    wb.save(dst)
    return [str(dst)]


register_tool(Tool("text_stats", "compare", "Подсчёт слов и знаков",
                   "Считает слова, знаки с пробелами и без, страницы, время чтения и озвучки, читаемость и частые слова.",
                   run_text_stats, inputs=DOC_IN,
                   params=[Param("report", "Сохранить отчёт в Excel", "bool", True)],
                   emoji="🔢", keywords="подсчёт слов символов знаков количество страниц время чтения озвучки"))


def _shingles(text: str, k: int = 5) -> set:
    w = [x.lower() for x in re.findall(r"\w+", text)]
    return {" ".join(w[i:i + k]) for i in range(max(0, len(w) - k + 1))}


def run_similarity(ctx: RunContext) -> list[str]:
    if len(ctx.files) < 2:
        raise UserError("Добавь хотя бы два документа: проверю, сколько текста у них совпадает.")
    texts = {}
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files) * 2)
        texts[f] = extract_text(f, None)
    sh = {f: _shingles(t) for f, t in texts.items()}
    files = list(texts)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Совпадения"
    ws.append(["Документ 1", "Документ 2", "Совпадает текста, %", "Доля док. 1 в док. 2, %", "Пример общего куска"])
    for c in ws[1]:
        c.font = Font(bold=True)
    pairs = []
    for i in range(len(files)):
        for j in range(i + 1, len(files)):
            a, b = sh[files[i]], sh[files[j]]
            inter = a & b
            jac = 100 * len(inter) / max(1, len(a | b))
            cover = 100 * len(inter) / max(1, len(a))
            sample = ""
            if inter:
                sm = difflib.SequenceMatcher(None, texts[files[i]], texts[files[j]], autojunk=False)
                m = sm.find_longest_match(0, len(texts[files[i]]), 0, len(texts[files[j]]))
                sample = texts[files[i]][m.a:m.a + min(m.size, 200)].replace("\n", " ")
            pairs.append((jac, files[i], files[j], cover, sample))
    pairs.sort(reverse=True)
    for jac, a, b, cover, sample in pairs:
        ws.append([Path(a).name, Path(b).name, round(jac, 1), round(cover, 1), sample])
        if jac >= 30:
            for c in ws[ws.max_row]:
                c.fill = PatternFill("solid", fgColor="FECACA" if jac >= 60 else "FEF08A")
        ctx.log(f"{Path(a).name} ↔ {Path(b).name}: совпадает {jac:.1f}%")
    for col, w in zip("ABCDE", (32, 32, 14, 14, 80)):
        ws.column_dimensions[col].width = w
    dst = ctx.out_path(ctx.files[0], " (совпадения)", ".xlsx")
    wb.save(dst)
    return [str(dst)]


register_tool(Tool("text_similarity", "compare", "Найти одинаковый текст",
                   "Проверяет, сколько текста совпадает между документами: списанные куски, повторы, копии рефератов.",
                   run_similarity, inputs=DOC_IN,
                   emoji="🧬", keywords="одинаковый текст совпадения плагиат уникальность повторы списал"))


# ============================================================== данные плюс

def run_clean(ctx: RunContext) -> list[str]:
    outs = []
    for f in ctx.files:
        sheets = []
        total = Counter()
        for name, rows in read_tables(f):
            rows = [list(r) for r in rows]
            if ctx.p("trim", True):
                rows = [[(re.sub(r"\s+", " ", v).strip() if isinstance(v, str) else v) for v in r] for r in rows]
            if ctx.p("numbers", True):
                new = []
                for r in rows:
                    nr = [_num(v) if isinstance(v, str) else v for v in r]
                    total["чисел из текста"] += sum(1 for a, b in zip(r, nr) if a != b)
                    new.append(nr)
                rows = new
            if ctx.p("empty", True):
                before = len(rows)
                rows = [r for r in rows if any(v not in (None, "") for v in r)]
                total["пустых строк"] += before - len(rows)
                if rows:
                    width = max(len(r) for r in rows)
                    keep = [c for c in range(width) if any(c < len(r) and r[c] not in (None, "") for r in rows)]
                    total["пустых столбцов"] += width - len(keep)
                    rows = [[r[c] if c < len(r) else None for c in keep] for r in rows]
            if ctx.p("dupes", True) and rows:
                seen, out = set(), [rows[0]]
                for r in rows[1:]:
                    key = tuple(_norm(v).lower() for v in r)
                    if key in seen:
                        total["повторов"] += 1
                        continue
                    seen.add(key)
                    out.append(r)
                rows = out
            if ctx.p("phones", False):
                for r in rows:
                    for ci, v in enumerate(r):
                        if isinstance(v, (str, int)) and re.fullmatch(r"[\s\-\(\)+\d]{10,18}", str(v)):
                            d = re.sub(r"\D", "", str(v))
                            if len(d) == 11 and d.startswith("80"):          # белорусский 8 0XX
                                r[ci] = f"+375 {d[2:4]} {d[4:7]}-{d[7:9]}-{d[9:]}"
                                total["телефонов"] += 1
                            elif len(d) == 11 and d[0] in "78":
                                r[ci] = f"+7 {d[1:4]} {d[4:7]}-{d[7:9]}-{d[9:]}"
                                total["телефонов"] += 1
                            elif len(d) == 12 and d.startswith("375"):
                                r[ci] = f"+375 {d[3:5]} {d[5:8]}-{d[8:10]}-{d[10:]}"
                                total["телефонов"] += 1
            if ctx.p("case", "Как было") != "Как было":
                fn = {"Первая буква большая": lambda s: s[:1].upper() + s[1:].lower(),
                      "Каждое Слово С Большой": lambda s: s.title(),
                      "ВСЕ ПРОПИСНЫЕ": str.upper, "все строчные": str.lower}[ctx.p("case")]
                rows = [rows[0]] + [[fn(v) if isinstance(v, str) else v for v in r] for r in rows[1:]] if rows else rows
            sheets.append((name, rows))
        dst = ctx.out_path(f, " (чисто)", ".xlsx")
        write_xlsx(sheets, dst, header=ctx.p("header", True))
        ctx.log(f"✔ {Path(f).name}: убрано — " + (", ".join(f"{k}: {v}" for k, v in total.items() if v) or "ничего лишнего"))
        outs.append(str(dst))
    return outs


register_tool(Tool("data_clean", "data", "Почистить таблицу",
                   "Убирает лишние пробелы, пустые строки и столбцы, повторы, превращает «числа-текст» в числа, "
                   "приводит телефоны к одному виду.",
                   run_clean, inputs=TABLE_IN,
                   params=[Param("trim", "Убрать лишние пробелы", "bool", True),
                           Param("empty", "Удалить пустые строки и столбцы", "bool", True),
                           Param("dupes", "Удалить повторяющиеся строки", "bool", True),
                           Param("numbers", "Числа из текста сделать числами", "bool", True),
                           Param("phones", "Телефоны в один вид (+7 / +375)", "bool", False),
                           Param("case", "Регистр текста", "choice", "Как было",
                                 ["Как было", "Первая буква большая", "Каждое Слово С Большой", "ВСЕ ПРОПИСНЫЕ",
                                  "все строчные"]),
                           Param("header", "Первая строка — заголовки", "bool", True)],
                   emoji="🧹", keywords="почистить таблицу дубли пробелы пустые строки повторы привести в порядок"))


def run_merge_tables(ctx: RunContext) -> list[str]:
    how = ctx.p("how", "Всё в одну таблицу")
    add_src = ctx.p("source", True)
    sheets_out = []
    header = None
    big: list[list] = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        for name, rows in read_tables(f):
            if not rows:
                continue
            label = Path(f).stem + ("" if name == Path(f).stem[:31] else f" / {name}")
            if how == "Каждый файл на свой лист":
                sheets_out.append((label[:31], rows))
                continue
            hdr, body = (rows[0], rows[1:]) if ctx.p("header", True) else (None, rows)
            if header is None:
                header = list(hdr) if hdr else None
            elif hdr and [str(x) for x in hdr] != [str(x) for x in header]:
                # столбцы в другом порядке или новые — подстраиваемся по названиям
                for h in hdr:
                    if str(h) not in [str(x) for x in header]:
                        header.append(h)
                idx = [[str(x) for x in hdr].index(str(h)) if str(h) in [str(x) for x in hdr] else None
                       for h in header]
                body = [[(r[k] if k is not None and k < len(r) else None) for k in idx] for r in body]
            big += [(([label] if add_src else []) + list(r)) for r in body]
    if how == "Каждый файл на свой лист":
        sheets = sheets_out
    else:
        hdr_row = ((["Источник"] if add_src else []) + list(header)) if header else None
        sheets = [("Всё вместе", ([hdr_row] if hdr_row else []) + big)]
    dst = unique_path(Path(ctx.out_dir_for(ctx.files[0])) / ((ctx.p("name", "") or "Объединённая таблица") + ".xlsx"))
    write_xlsx(sheets, dst, header=ctx.p("header", True))
    ctx.log(f"✔ Строк: {len(big)}" if big else f"✔ Листов: {len(sheets)}")
    return [str(dst)]


register_tool(Tool("data_merge", "data", "Объединить таблицы",
                   "Сливает несколько Excel/CSV (и все листы) в одну таблицу с колонкой «Источник» или раскладывает "
                   "их по листам одного файла. Столбцы подстраиваются по названиям.",
                   run_merge_tables, inputs=TABLE_IN,
                   params=[Param("how", "Как", "choice", "Всё в одну таблицу",
                                 ["Всё в одну таблицу", "Каждый файл на свой лист"]),
                           Param("source", "Добавить колонку «Источник»", "bool", True),
                           Param("header", "В каждой таблице первая строка — заголовки", "bool", True),
                           Param("name", "Имя файла", "text", "Объединённая таблица")],
                   emoji="🧩", keywords="объединить таблицы склеить excel листы свести файлы в один"))


def run_split_table(ctx: RunContext) -> list[str]:
    outs = []
    by = ctx.p("by", "По значению столбца")
    col = (ctx.p("column", "") or "").strip()
    n = max(1, int(ctx.p("rows", 1000)))
    as_files = ctx.p("into", "Отдельные файлы") == "Отдельные файлы"
    for f in ctx.files:
        name, rows = read_tables(f)[0]
        if not rows:
            continue
        hdr, body = rows[0], rows[1:]
        parts: dict[str, list] = {}
        if by == "По значению столбца":
            hs = [str(h).strip().lower() for h in hdr]
            if col.lower() in hs:
                ci = hs.index(col.lower())
            elif re.fullmatch(r"[A-Za-z]{1,2}", col):
                from openpyxl.utils import column_index_from_string
                ci = column_index_from_string(col.upper()) - 1
            else:
                raise UserError(f"Нет столбца «{col}». Есть: " + ", ".join(str(h) for h in hdr))
            for r in body:
                key = _norm(r[ci] if ci < len(r) else "") or "(пусто)"
                parts.setdefault(key, []).append(r)
        else:
            for k in range(0, len(body), n):
                parts[f"Часть {k // n + 1}"] = body[k:k + n]
        if as_files:
            folder = unique_path(Path(ctx.out_dir_for(f)) / (Path(f).stem + " — разбито"))
            folder.mkdir(parents=True)
            for key, rs in parts.items():
                fn = re.sub(r'[<>:"/\\|?*]', "_", key)[:80]
                outs.append(str(write_xlsx([(key, [hdr] + rs)], folder / f"{fn}.xlsx")))
        else:
            dst = ctx.out_path(f, " (по листам)", ".xlsx")
            write_xlsx([(k, [hdr] + rs) for k, rs in parts.items()], dst)
            outs.append(str(dst))
        ctx.log(f"✔ {Path(f).name}: частей {len(parts)}")
    return outs


register_tool(Tool("data_split", "data", "Разбить таблицу",
                   "Делит таблицу по значению столбца (например, по менеджеру или городу) или по N строк — на отдельные "
                   "файлы или листы.",
                   run_split_table, inputs=TABLE_IN,
                   params=[Param("by", "Как делить", "choice", "По значению столбца",
                                 ["По значению столбца", "По количеству строк"]),
                           Param("column", "Столбец (название или буква)", "text", ""),
                           Param("rows", "Строк в части", "int", 1000),
                           Param("into", "Куда", "choice", "Отдельные файлы", ["Отдельные файлы", "Листы одного файла"])],
                   emoji="✂", keywords="разбить разделить таблицу по столбцу по менеджерам на файлы листы"))


def _xml_tag(s: str) -> str:
    t = re.sub(r"[^\w\-.]", "_", str(s).strip()) or "поле"
    return ("_" + t) if re.match(r"[\d\-.]", t) else t


def run_data_convert(ctx: RunContext) -> list[str]:
    fmt = ctx.p("format", "JSON")
    outs = []
    for f in ctx.files:
        sheets = read_tables(f)
        if fmt == "Excel":
            dst = ctx.out_path(f, "", ".xlsx")
            write_xlsx(sheets, dst)
        elif fmt in ("CSV", "CSV для Excel (;)"):
            name, rows = sheets[0]
            dst = ctx.out_path(f, "", ".csv")
            delim = ";" if fmt.startswith("CSV для") else ","
            with open(dst, "w", newline="", encoding="utf-8-sig") as fo:
                csv.writer(fo, delimiter=delim).writerows([["" if v is None else v for v in r] for r in rows])
            if len(sheets) > 1:
                ctx.log(f"В CSV помещается один лист, взял «{name}».")
        elif fmt == "JSON":
            data = {}
            for name, rows in sheets:
                if not rows:
                    continue
                hdr = [str(h) if h not in (None, "") else f"поле{i + 1}" for i, h in enumerate(rows[0])]
                data[name] = [{h: (r[i] if i < len(r) else None) for i, h in enumerate(hdr)} for r in rows[1:]]
            dst = ctx.out_path(f, "", ".json")
            payload = next(iter(data.values())) if len(data) == 1 else data
            dst.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), "utf-8")
        else:   # XML
            from xml.sax.saxutils import escape
            lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<данные>"]
            for name, rows in sheets:
                if not rows:
                    continue
                hdr = [_xml_tag(h if h not in (None, "") else f"поле{i + 1}") for i, h in enumerate(rows[0])]
                lines.append(f'  <лист имя="{escape(str(name))}">')
                for r in rows[1:]:
                    lines.append("    <запись>" + "".join(
                        f"<{h}>{escape('' if (r[i] if i < len(r) else None) is None else str(r[i]))}</{h}>"
                        for i, h in enumerate(hdr)) + "</запись>")
                lines.append("  </лист>")
            lines.append("</данные>")
            dst = ctx.out_path(f, "", ".xml")
            dst.write_text("\n".join(lines), "utf-8")
        ctx.log(f"✔ {Path(f).name} → {dst.name}")
        outs.append(str(dst))
    return outs


register_tool(Tool("data_convert", "data", "CSV ↔ JSON ↔ XML ↔ Excel",
                   "Переводит таблицы между форматами: Excel, CSV (в том числе с «;» для русского Excel), JSON, XML.",
                   run_data_convert, inputs=TABLE_IN,
                   params=[Param("format", "В какой формат", "choice", "JSON",
                                 ["JSON", "XML", "Excel", "CSV", "CSV для Excel (;)"])],
                   emoji="🔁", keywords="csv json xml конвертировать данные формат выгрузка"))


def fetch_html(url: str) -> str:
    import ssl
    import urllib.request
    if not re.match(r"https?://", url):
        url = "https://" + url
    ctx_ssl = ssl.create_default_context()
    try:
        import certifi
        ctx_ssl = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) OfficeStudio",
                                               "Accept-Language": "ru,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=ctx_ssl) as r:
            raw = r.read()
            enc = r.headers.get_content_charset() or "utf-8"
    except Exception as e:
        raise UserError(f"Сайт не открылся: {e}")
    try:
        return raw.decode(enc, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def html_tables(html_text: str) -> list[tuple[str, list[list]]]:
    import lxml.html
    doc = lxml.html.fromstring(html_text)
    out = []
    for ti, t in enumerate(doc.iter("table"), 1):
        rows = []
        spans: dict[int, list] = {}
        for tr in t.iter("tr"):
            if tr.getparent() is not None and tr.getparent().tag not in ("table", "thead", "tbody", "tfoot"):
                continue
            row, col = [], 0
            cells = [c for c in tr if c.tag in ("td", "th")]
            ci = 0
            while ci < len(cells) or col in spans:
                if col in spans and spans[col][0] > 0:
                    row.append(spans[col][1])
                    spans[col][0] -= 1
                    if spans[col][0] == 0:
                        del spans[col]
                    col += 1
                    continue
                if ci >= len(cells):
                    break
                c = cells[ci]
                ci += 1
                txt = re.sub(r"\s+", " ", c.text_content()).strip()
                val = _num(re.sub(r"\[\d+\]", "", txt))
                cs = int(c.get("colspan", "1") or 1) if str(c.get("colspan", "1")).isdigit() else 1
                rs = int(c.get("rowspan", "1") or 1) if str(c.get("rowspan", "1")).isdigit() else 1
                for k in range(cs):
                    row.append(val)
                    if rs > 1:
                        spans[col] = [rs - 1, val]
                    col += 1
            if any(v not in (None, "") for v in row):
                rows.append(row)
        if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
            cap = t.find("caption")
            name = re.sub(r"\s+", " ", cap.text_content()).strip()[:28] if cap is not None else f"Таблица {ti}"
            out.append((name or f"Таблица {ti}", rows))
    return out


def run_web_tables(ctx: RunContext) -> list[str]:
    url = (ctx.p("url", "") or "").strip()
    if not url:
        raise UserError("Вставь адрес страницы с таблицей.")
    ctx.log("Открываю страницу…")
    tables = html_tables(fetch_html(url))
    if not tables:
        raise UserError("На этой странице не нашлось таблиц (или сайт показывает их только в браузере после загрузки).")
    only = (ctx.p("which", "") or "").strip()
    if only:
        idx = []
        for part in re.split(r"[,; ]+", only):
            if part.isdigit():
                idx.append(int(part) - 1)
        tables = [tables[i] for i in idx if 0 <= i < len(tables)] or tables
    host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
    dst = unique_path(Path(ctx.out_dir_for(None)) / f"Таблицы с {host}.xlsx")
    write_xlsx(tables, dst)
    ctx.log(f"✔ Таблиц: {len(tables)} → {dst.name}")
    return [str(dst)]


register_tool(Tool("web_tables", "data", "Таблицы с сайта в Excel",
                   "Забирает таблицы со страницы сайта (Википедия, курсы, прайсы, расписания) в Excel, по листу на таблицу.",
                   run_web_tables, needs_files=False, inputs="*",
                   params=[Param("url", "Адрес страницы", "text", ""),
                           Param("which", "Какие таблицы (номера через запятую, пусто — все)", "text", "")],
                   emoji="🌐", keywords="таблица с сайта страницы интернет википедия парсинг в эксель"))
