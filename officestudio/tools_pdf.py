"""Группа 4: PDF-инструменты."""
from __future__ import annotations

import math
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, find_font_file, human_size, parse_pages, register_tool


def _open(path: str, password: str = ""):
    import pymupdf
    d = pymupdf.open(path)
    if d.needs_pass:
        if not password or not d.authenticate(password):
            d.close()
            raise UserError(f"{Path(path).name} защищён паролем. Укажи пароль в поле «Пароль файла».")
    return d


def _save(doc, dst: Path) -> None:
    doc.save(dst, garbage=3, deflate=True)


def merge_pdfs(files: list[str], dst: Path, password: str = "") -> Path:
    import pymupdf
    out = pymupdf.open()
    for f in files:
        if Path(f).suffix.lower() != ".pdf":
            raise UserError(f"{Path(f).name} не PDF. Сначала переведи его в PDF конвертером.")
        with _open(f, password) as d:
            out.insert_pdf(d)
    _save(out, dst)
    out.close()
    return dst


PWD = Param("password", "Пароль файла (если есть)", "password", "")


# ---------------------------------------------------------------- объединить

def run_merge(ctx: RunContext) -> list[str]:
    if len(ctx.files) < 2:
        raise UserError("Добавь хотя бы два PDF.")
    name = ctx.p("name", "").strip() or f"{Path(ctx.files[0]).stem} (объединённый)"
    dst = ctx.out_path(ctx.files[0], "", ".pdf", stem=name)
    merge_pdfs(ctx.files, dst, ctx.p("password", ""))
    ctx.log(f"Склеил {len(ctx.files)} файлов: {dst.name}")
    return [str(dst)]


register_tool(Tool("pdf_merge", "pdf", "Объединить PDF",
                   "Склеивает несколько PDF в один в порядке списка.",
                   run_merge, inputs=".pdf",
                   params=[Param("name", "Имя итогового файла", "text", ""), PWD],
                   emoji="🧷", keywords="склеить соединить объединить"))


# ---------------------------------------------------------------- разделить

def run_split(ctx: RunContext) -> list[str]:
    import pymupdf
    mode = ctx.p("mode", "Каждая страница отдельно")
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            n = d.page_count
            chunks: list[list[int]] = []
            if mode == "Каждая страница отдельно":
                chunks = [[i] for i in range(n)]
            elif mode == "По N страниц":
                k = max(1, int(ctx.p("n", 1)))
                chunks = [list(range(i, min(i + k, n))) for i in range(0, n, k)]
            else:  # по диапазонам
                spec = ctx.p("ranges", "").strip()
                if not spec:
                    raise UserError("Укажи диапазоны, например: 1-3; 4-10; 11-")
                for part in spec.replace("\n", ";").split(";"):
                    if part.strip():
                        chunks.append(parse_pages(part, n))
            folder = ctx.out_dir_for(f) / f"{Path(f).stem} (части)"
            folder.mkdir(exist_ok=True)
            for ci, ch in enumerate(chunks):
                ctx.progress(ci, len(chunks))
                part = pymupdf.open()
                for pi in ch:
                    part.insert_pdf(d, from_page=pi, to_page=pi)
                label = f"стр{ch[0] + 1}" if len(ch) == 1 else f"стр{ch[0] + 1}-{ch[-1] + 1}"
                dst = folder / f"{Path(f).stem}_{label}.pdf"
                _save(part, dst)
                part.close()
                outs.append(str(dst))
        ctx.log(f"{Path(f).name}: {len(chunks)} частей в папке «{folder.name}»")
    return outs


register_tool(Tool("pdf_split", "pdf", "Разделить PDF",
                   "Режет PDF на страницы, на куски по N страниц или по своим диапазонам.",
                   run_split, inputs=".pdf",
                   params=[Param("mode", "Как резать", "choice", "Каждая страница отдельно",
                                 ["Каждая страница отдельно", "По N страниц", "По диапазонам"]),
                           Param("n", "N страниц в куске", "int", 2),
                           Param("ranges", "Диапазоны (через ;)", "text", "", help="например 1-3; 4-10; 11-"),
                           PWD],
                   emoji="✂", keywords="разрезать разбить разделить страницы"))


# ---------------------------------------------------------------- страницы: повернуть, удалить, переставить

def run_rotate(ctx: RunContext) -> list[str]:
    angle = int(str(ctx.p("angle", "90")).replace("°", "").split()[0])
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            for pi in parse_pages(ctx.p("pages", ""), d.page_count):
                pg = d[pi]
                pg.set_rotation((pg.rotation + angle) % 360)
            dst = ctx.out_path(f, " (повёрнут)", ".pdf")
            _save(d, dst)
            outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


register_tool(Tool("pdf_rotate", "pdf", "Повернуть страницы",
                   "Поворачивает все или выбранные страницы.",
                   run_rotate, inputs=".pdf",
                   params=[Param("angle", "Угол", "choice", "90", ["90", "180", "270"], help="по часовой"),
                           Param("pages", "Страницы", "pages", ""), PWD],
                   emoji="🔃", keywords="повернуть развернуть"))


def run_pages(ctx: RunContext) -> list[str]:
    action = ctx.p("action", "Оставить только указанные")
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            n = d.page_count
            sel = parse_pages(ctx.p("pages", ""), n)
            if action == "Удалить указанные":
                keep = [i for i in range(n) if i not in set(sel)]
            elif action == "Обратный порядок":
                keep = list(range(n - 1, -1, -1))
            else:  # оставить / новый порядок
                keep = sel
            if not keep:
                raise UserError("После этого не останется ни одной страницы.")
            d.select(keep)
            dst = ctx.out_path(f, " (страницы)", ".pdf")
            _save(d, dst)
            outs.append(str(dst))
            ctx.log(f"{Path(f).name}: было {n} стр., стало {len(keep)}")
    return outs


register_tool(Tool("pdf_pages", "pdf", "Удалить и переставить страницы",
                   "Удаляет страницы, оставляет нужные или меняет порядок: «3,1,2,4-» ставит 3-ю первой.",
                   run_pages, inputs=".pdf",
                   params=[Param("action", "Что сделать", "choice", "Оставить только указанные",
                                 ["Оставить только указанные", "Удалить указанные", "Обратный порядок"],
                                 help="«Оставить» в заданном порядке = перестановка"),
                           Param("pages", "Страницы", "pages", ""), PWD],
                   emoji="📑", keywords="удалить страницы порядок переставить извлечь страницы"))


# ---------------------------------------------------------------- сжать

LEVELS = {
    "Лёгкое (без потери качества)": None,
    "Среднее (150 dpi)": (150, 75),
    "Сильное (96 dpi)": (96, 55),
    "Максимальное (72 dpi)": (72, 40),
}


def run_compress(ctx: RunContext) -> list[str]:
    import os
    level = LEVELS.get(ctx.p("level"), (150, 75))
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        before = os.path.getsize(f)
        with _open(f, ctx.p("password", "")) as d:
            if level:
                dpi, q = level
                try:
                    d.rewrite_images(dpi_threshold=dpi + 10, dpi_target=dpi, quality=q,
                                     lossy=True, lossless=True, bitonal=True, color=True, gray=True,
                                     set_to_gray=bool(ctx.p("gray", False)))
                except TypeError:
                    d.rewrite_images(dpi_threshold=dpi + 10, dpi_target=dpi, quality=q)
            try:
                d.subset_fonts()
            except Exception:
                pass
            dst = ctx.out_path(f, " (сжатый)", ".pdf")
            d.save(dst, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True, use_objstms=1)
        after = os.path.getsize(dst)
        if after >= before:
            ctx.log(f"{Path(f).name}: файл уже сжат, меньше не стало ({human_size(before)})")
        else:
            ctx.log(f"{Path(f).name}: {human_size(before)} → {human_size(after)} (−{100 - after * 100 // before}%)")
        outs.append(str(dst))
    return outs


register_tool(Tool("pdf_compress", "pdf", "Сжать PDF",
                   "Уменьшает размер PDF: пережимает картинки и чистит лишнее.",
                   run_compress, inputs=".pdf",
                   params=[Param("level", "Сила сжатия", "choice", "Среднее (150 dpi)", list(LEVELS)),
                           Param("gray", "Сделать чёрно-белым", "bool", False), PWD],
                   emoji="🗜", keywords="сжать уменьшить размер вес"))


# ---------------------------------------------------------------- пароль

def run_protect(ctx: RunContext) -> list[str]:
    import pymupdf
    pw = ctx.p("new_password", "")
    if not pw:
        raise UserError("Впиши пароль, который поставить на файл.")
    perm = pymupdf.PDF_PERM_ACCESSIBILITY
    if ctx.p("allow_print", True):
        perm |= pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ
    if ctx.p("allow_copy", False):
        perm |= pymupdf.PDF_PERM_COPY
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            dst = ctx.out_path(f, " (с паролем)", ".pdf")
            d.save(dst, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=pw,
                   owner_pw=ctx.p("owner_password", "") or pw + "_owner", permissions=perm, garbage=3, deflate=True)
            outs.append(str(dst))
    ctx.log(f"Пароль поставлен на {len(outs)} файл(ов). Не забудь его!")
    return outs


register_tool(Tool("pdf_protect", "pdf", "Поставить пароль",
                   "Шифрует PDF паролем (AES-256), можно запретить печать и копирование.",
                   run_protect, inputs=".pdf",
                   params=[Param("new_password", "Новый пароль на открытие", "password", ""),
                           Param("owner_password", "Пароль владельца (необязательно)", "password", ""),
                           Param("allow_print", "Разрешить печать", "bool", True),
                           Param("allow_copy", "Разрешить копирование текста", "bool", False), PWD],
                   emoji="🔐", keywords="пароль защитить зашифровать"))


def run_unprotect(ctx: RunContext) -> list[str]:
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            dst = ctx.out_path(f, " (без пароля)", ".pdf")
            d.save(dst, garbage=3, deflate=True)
            outs.append(str(dst))
    ctx.log(f"Пароль снят: {len(outs)}")
    return outs


register_tool(Tool("pdf_unprotect", "pdf", "Снять пароль",
                   "Сохраняет копию PDF без пароля (нужно знать пароль).",
                   run_unprotect, inputs=".pdf", params=[PWD],
                   emoji="🔓", keywords="снять пароль убрать защиту"))


# ---------------------------------------------------------------- водяной знак, номера

def _color(name: str) -> tuple:
    return {"Серый": (0.5, 0.5, 0.5), "Красный": (0.85, 0.1, 0.1), "Синий": (0.1, 0.3, 0.85),
            "Чёрный": (0, 0, 0)}.get(name, (0.5, 0.5, 0.5))


def run_watermark(ctx: RunContext) -> list[str]:
    import pymupdf
    text = ctx.p("text", "").strip()
    if not text:
        raise UserError("Впиши текст водяного знака.")
    font = find_font_file()
    size = int(ctx.p("size", 80))
    opacity = max(5, min(100, int(ctx.p("opacity", 25)))) / 100
    diag = ctx.p("position") == "По диагонали"
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            pages = parse_pages(ctx.p("pages", ""), d.page_count)
            for k, pi in enumerate(pages):
                ctx.progress(k, len(pages))
                page = d[pi]
                r = page.rect
                fnt = pymupdf.Font(fontfile=font) if font else pymupdf.Font("helv")
                fs = size
                tw = fnt.text_length(text, fontsize=fs)
                maxw = (math.hypot(r.width, r.height) * 0.8) if diag else r.width * 0.9
                if tw > maxw:
                    fs = fs * maxw / tw
                    tw = fnt.text_length(text, fontsize=fs)
                center = pymupdf.Point(r.width / 2, r.height / 2)
                if ctx.p("position") == "Внизу":
                    center = pymupdf.Point(r.width / 2, r.height - 40)
                elif ctx.p("position") == "Вверху":
                    center = pymupdf.Point(r.width / 2, 50)
                start = pymupdf.Point(center.x - tw / 2, center.y + fs / 3)
                angle = math.degrees(math.atan2(r.height, r.width)) if diag else 0
                tw_ = pymupdf.TextWriter(page.rect, opacity=opacity, color=_color(ctx.p("color")))
                tw_.append(start, text, font=fnt, fontsize=fs)
                # текст пишем в "неповёрнутой" системе координат страницы
                tw_.write_text(page, morph=(center, pymupdf.Matrix(angle)) if angle else None,
                               overlay=ctx.p("over", True))
            dst = ctx.out_path(f, " (водяной знак)", ".pdf")
            _save(d, dst)
            outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


register_tool(Tool("pdf_watermark", "pdf", "Водяной знак",
                   "Ставит полупрозрачную надпись на страницы: «ОБРАЗЕЦ», «Конфиденциально», название фирмы.",
                   run_watermark, inputs=".pdf",
                   params=[Param("text", "Текст", "text", "ОБРАЗЕЦ"),
                           Param("position", "Где", "choice", "По диагонали", ["По диагонали", "По центру", "Вверху", "Внизу"]),
                           Param("size", "Размер шрифта", "int", 80),
                           Param("opacity", "Непрозрачность, %", "int", 25),
                           Param("color", "Цвет", "choice", "Серый", ["Серый", "Красный", "Синий", "Чёрный"]),
                           Param("over", "Поверх содержимого", "bool", True),
                           Param("pages", "Страницы", "pages", ""), PWD],
                   emoji="💧", keywords="водяной знак надпись образец"))


def run_numbers(ctx: RunContext) -> list[str]:
    import pymupdf
    font = find_font_file()
    fmt = ctx.p("format", "{n}")
    start = int(ctx.p("start", 1))
    size = int(ctx.p("size", 11))
    pos = ctx.p("position", "Внизу по центру")
    skip_first = ctx.p("skip_first", False)
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            total = d.page_count
            fnt = pymupdf.Font(fontfile=font) if font else pymupdf.Font("helv")
            for pi in range(total):
                ctx.progress(pi, total)
                if skip_first and pi == 0:
                    continue
                num = pi + start - (1 if skip_first else 0)
                label = fmt.replace("{n}", str(num)).replace("{total}", str(total + start - 1 - (1 if skip_first else 0)))
                page = d[pi]
                r = page.rect
                w = fnt.text_length(label, fontsize=size)
                y = 28 if pos.startswith("Вверху") else r.height - 22
                if pos.endswith("по центру"):
                    x = (r.width - w) / 2
                elif pos.endswith("справа"):
                    x = r.width - w - 36
                else:
                    x = 36
                twr = pymupdf.TextWriter(page.rect)
                twr.append((x, y), label, font=fnt, fontsize=size)
                twr.write_text(page)
            dst = ctx.out_path(f, " (с номерами)", ".pdf")
            _save(d, dst)
            outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


register_tool(Tool("pdf_numbers", "pdf", "Номера страниц",
                   "Проставляет номера страниц. Шаблон: {n} номер, {total} всего, например «Стр. {n} из {total}».",
                   run_numbers, inputs=".pdf",
                   params=[Param("format", "Шаблон", "text", "{n}"),
                           Param("position", "Где", "choice", "Внизу по центру",
                                 ["Внизу по центру", "Внизу справа", "Внизу слева", "Вверху по центру", "Вверху справа", "Вверху слева"]),
                           Param("start", "Начать с номера", "int", 1),
                           Param("size", "Размер шрифта", "int", 11),
                           Param("skip_first", "Не нумеровать первую (титул)", "bool", False), PWD],
                   emoji="🔢", keywords="номера страниц пронумеровать нумерация"))


# ---------------------------------------------------------------- извлечь

def run_extract_images(ctx: RunContext) -> list[str]:
    outs = []
    min_px = int(ctx.p("min_size", 50))
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            folder = ctx.out_dir_for(f) / f"{Path(f).stem} (картинки из PDF)"
            folder.mkdir(exist_ok=True)
            seen = set()
            for pi in range(d.page_count):
                ctx.progress(pi, d.page_count)
                for img in d.get_page_images(pi, full=True):
                    xref = img[0]
                    if xref in seen:
                        continue
                    seen.add(xref)
                    info = d.extract_image(xref)
                    if not info or info.get("width", 0) < min_px or info.get("height", 0) < min_px:
                        continue
                    dst = folder / f"стр{pi + 1:03d}_{xref}.{info['ext']}"
                    dst.write_bytes(info["image"])
                    outs.append(str(dst))
        ctx.log(f"{Path(f).name}: вытащил {len(outs)} картинок")
    if not outs:
        ctx.log("Картинок не нашлось (или все меньше минимального размера).")
    return outs


register_tool(Tool("pdf_extract_images", "pdf", "Вытащить картинки",
                   "Сохраняет все картинки из PDF в оригинальном качестве.",
                   run_extract_images, inputs=".pdf",
                   params=[Param("min_size", "Пропускать картинки меньше (px)", "int", 50), PWD],
                   emoji="🖼", keywords="извлечь картинки фото из пдф"))


def run_extract_text(ctx: RunContext) -> list[str]:
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            pages = parse_pages(ctx.p("pages", ""), d.page_count)
            parts = []
            for pi in pages:
                t = d[pi].get_text("text", sort=True)
                parts.append(f"===== Страница {pi + 1} =====\n{t}" if ctx.p("marks", True) else t)
            text = "\n".join(parts)
            dst = ctx.out_path(f, " (текст)", ".txt")
            dst.write_text(text, "utf-8")
            outs.append(str(dst))
            if len(text.strip()) < 20:
                ctx.log(f"{Path(f).name}: текста почти нет. Похоже на скан, нужен этап «Распознавание текста».")
    ctx.log(f"Готово: {len(outs)}")
    return outs


register_tool(Tool("pdf_extract_text", "pdf", "Вытащить текст",
                   "Сохраняет текст PDF в .txt, по порядку чтения.",
                   run_extract_text, inputs=".pdf",
                   params=[Param("pages", "Страницы", "pages", ""),
                           Param("marks", "Подписывать номера страниц", "bool", True), PWD],
                   emoji="🔤", keywords="текст из пдф скопировать"))


# ---------------------------------------------------------------- свойства

def run_info(ctx: RunContext) -> list[str]:
    import os
    outs = []
    for f in ctx.files:
        with _open(f, ctx.p("password", "")) as d:
            md = d.metadata or {}
            ctx.log(f"■ {Path(f).name}: {d.page_count} стр., {human_size(os.path.getsize(f))}, "
                    f"автор «{md.get('author', '')}», название «{md.get('title', '')}», "
                    f"программа «{md.get('producer', '')}»")
            changed = False
            for key in ("title", "author", "subject", "keywords"):
                v = ctx.p(key, "")
                if v:
                    md[key] = "" if v == "-" else v
                    changed = True
            if ctx.p("clear", False):
                md = {k: "" for k in md}
                d.del_xml_metadata()
                changed = True
            if changed:
                d.set_metadata(md)
                dst = ctx.out_path(f, " (свойства)", ".pdf")
                _save(d, dst)
                outs.append(str(dst))
    if not outs:
        ctx.log("Свойства показаны выше. Чтобы поменять, заполни поля и запусти ещё раз.")
    return outs


register_tool(Tool("pdf_info", "pdf", "Свойства PDF",
                   "Показывает число страниц, автора, название и меняет или стирает их.",
                   run_info, inputs=".pdf",
                   params=[Param("title", "Новое название", "text", ""),
                           Param("author", "Новый автор", "text", ""),
                           Param("subject", "Тема", "text", ""),
                           Param("keywords", "Ключевые слова", "text", ""),
                           Param("clear", "Стереть все свойства", "bool", False), PWD],
                   emoji="ℹ", keywords="метаданные автор свойства информация"))
