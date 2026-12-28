"""Группа 3: конвертер."""
from __future__ import annotations

import csv
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, parse_pages, register_tool
from . import office_engine as oe

OFFICE_IN = " ".join(sorted(oe.WORD_EXT | oe.EXCEL_EXT | oe.PPT_EXT))
IMG_IN = ".jpg .jpeg .png .bmp .gif .tif .tiff .webp .heic .heif"


def _open_image(path: str):
    from PIL import Image
    if Path(path).suffix.lower() in (".heic", ".heif"):
        try:
            import pillow_heif  # type: ignore
            pillow_heif.register_heif_opener()
        except Exception:
            raise UserError("Для HEIC нужен модуль pillow-heif.")
    return Image.open(path)


# ---------------------------------------------------------------- офис → PDF

def run_office_to_pdf(ctx: RunContext) -> list[str]:
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        dst = ctx.out_path(f, "", ".pdf")
        oe.to_pdf(f, dst, ctx.log)
        ctx.log(f"Готово: {dst.name}")
        outs.append(str(dst))
    if ctx.p("merge") and len(outs) > 1:
        from .tools_pdf import merge_pdfs
        dst = ctx.out_path(ctx.files[0], " (все вместе)", ".pdf")
        merge_pdfs(outs, dst)
        ctx.log(f"Склеил в один: {dst.name}")
        outs.append(str(dst))
    return outs


register_tool(Tool(
    "office_to_pdf", "convert", "Word, Excel, PowerPoint → PDF",
    "Переводит документы, таблицы и презентации (DOCX, DOC, RTF, ODT, XLSX, XLS, CSV, PPTX и др.) в PDF.",
    run_office_to_pdf, inputs=OFFICE_IN,
    params=[Param("merge", "Склеить все результаты в один PDF", "bool", False)],
    emoji="📄", keywords="ворд пдф word pdf эксель excel презентация powerpoint конвертировать перевести",
))


# ---------------------------------------------------------------- PDF → Word

def run_pdf_to_word(ctx: RunContext) -> list[str]:
    from pdf2docx import Converter
    import pymupdf
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        with pymupdf.open(f) as d:
            if d.needs_pass:
                raise UserError(f"{Path(f).name} защищён паролем. Сначала сними пароль в PDF-инструментах.")
            pages = parse_pages(ctx.p("pages", ""), d.page_count)
        dst = ctx.out_path(f, "", ".docx")
        ctx.log(f"Перевожу {Path(f).name} в Word…")
        cv = Converter(f)
        try:
            cv.convert(str(dst), pages=pages)
        finally:
            cv.close()
        outs.append(str(dst))
        ctx.log(f"Готово: {dst.name}")
    return outs


register_tool(Tool(
    "pdf_to_word", "convert", "PDF → Word",
    "Делает из PDF редактируемый документ Word с сохранением оформления, таблиц и картинок. Для сканов нужен этап распознавания текста.",
    run_pdf_to_word, inputs=".pdf",
    params=[Param("pages", "Страницы", "pages", "", help="например 1-3,5; пусто = все")],
    emoji="📝", keywords="пдф в ворд docx редактировать",
))


# ---------------------------------------------------------------- PDF → Excel

def run_pdf_to_excel(ctx: RunContext) -> list[str]:
    import pdfplumber
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    outs = []
    per_sheet = ctx.p("mode") == "Каждая таблица на свой лист"
    for fi, f in enumerate(ctx.files):
        wb = Workbook()
        ws = wb.active
        ws.title = "Таблицы"
        row = 1
        n_tables = 0
        with pdfplumber.open(f) as pdf:
            pages = parse_pages(ctx.p("pages", ""), len(pdf.pages))
            for k, pi in enumerate(pages):
                ctx.progress(k, len(pages))
                page = pdf.pages[pi]
                found = page.extract_tables()
                if not found and ctx.p("borderless", True):
                    found = [t for t in page.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
                             if len(t) > 1 and max(len(r) for r in t) > 1]
                for t in found:
                    n_tables += 1
                    if per_sheet:
                        ws = wb.active if n_tables == 1 else wb.create_sheet()
                        ws.title = f"Стр{pi + 1}_таблица{n_tables}"[:31]
                        row = 1
                    else:
                        ws.cell(row, 1, f"Страница {pi + 1}, таблица {n_tables}")
                        row += 1
                    for r in t:
                        for c, val in enumerate(r, 1):
                            ws.cell(row, c, _num(val))
                        row += 1
                    row += 1
            if n_tables == 0:
                ctx.log("Таблиц не нашёл, переношу текст построчно.")
                for pi in pages:
                    for line in (pdf.pages[pi].extract_text() or "").splitlines():
                        ws.cell(row, 1, line)
                        row += 1
        for sh in wb.worksheets:
            for col in range(1, sh.max_column + 1):
                width = max((len(str(c.value)) for c in sh[get_column_letter(col)] if c.value is not None), default=8)
                sh.column_dimensions[get_column_letter(col)].width = min(60, max(8, width + 2))
        dst = ctx.out_path(f, "", ".xlsx")
        wb.save(dst)
        ctx.log(f"Готово: {dst.name} (таблиц: {n_tables})")
        outs.append(str(dst))
    return outs


def _num(v):
    if v is None:
        return None
    s = str(v).strip()
    t = s.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        if t and t.replace(".", "", 1).lstrip("-").isdigit():
            return float(t) if "." in t else int(t)
    except Exception:
        pass
    return s


register_tool(Tool(
    "pdf_to_excel", "convert", "PDF → Excel",
    "Вытаскивает таблицы из PDF в Excel. Числа становятся числами, можно считать формулами.",
    run_pdf_to_excel, inputs=".pdf",
    params=[Param("pages", "Страницы", "pages", ""),
            Param("mode", "Как раскладывать", "choice", "Все таблицы на один лист",
                  ["Все таблицы на один лист", "Каждая таблица на свой лист"]),
            Param("borderless", "Искать таблицы без линий", "bool", True)],
    emoji="📊", keywords="таблица xlsx эксель из пдф",
))


# ---------------------------------------------------------------- картинки ↔ PDF

def run_images_to_pdf(ctx: RunContext) -> list[str]:
    import io
    import pymupdf
    a4 = ctx.p("size") == "A4"
    margin = int(ctx.p("margin", 0)) if a4 else 0
    one = ctx.p("one_file", True)
    outs = []
    doc = pymupdf.open() if one else None
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        img = _open_image(f)
        try:
            from PIL import ImageOps
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        w, h = img.size
        target = doc if one else pymupdf.open()
        if a4:
            pw, ph = pymupdf.paper_size("a4")
            if w > h:
                pw, ph = ph, pw
            page = target.new_page(width=pw, height=ph)
            rect = pymupdf.Rect(margin, margin, pw - margin, ph - margin)
        else:
            page = target.new_page(width=w * 72 / 96, height=h * 72 / 96)
            rect = page.rect
        page.insert_image(rect, stream=buf.getvalue(), keep_proportion=True)
        if not one:
            dst = ctx.out_path(f, "", ".pdf")
            target.save(dst, garbage=3, deflate=True)
            outs.append(str(dst))
    if one and doc is not None:
        dst = ctx.out_path(ctx.files[0], " (из картинок)" if len(ctx.files) > 1 else "", ".pdf")
        doc.save(dst, garbage=3, deflate=True)
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)} PDF")
    return outs


register_tool(Tool(
    "images_to_pdf", "convert", "Картинки → PDF",
    "Собирает фото и картинки (JPG, PNG, WEBP, HEIC и др.) в один PDF или каждую в свой. Порядок можно менять в списке.",
    run_images_to_pdf, inputs=IMG_IN,
    params=[Param("one_file", "Все в один PDF", "bool", True),
            Param("size", "Размер страницы", "choice", "A4", ["A4", "Как у картинки"]),
            Param("margin", "Поля на A4 (пт)", "int", 20)],
    emoji="🖼", keywords="фото jpg png скан в пдф",
))


def run_pdf_to_images(ctx: RunContext) -> list[str]:
    import pymupdf
    fmt = ctx.p("format", "PNG").lower()
    ext = ".jpg" if fmt == "jpg" else ".png"
    dpi = int(ctx.p("dpi", 150))
    outs = []
    for f in ctx.files:
        with pymupdf.open(f) as d:
            pages = parse_pages(ctx.p("pages", ""), d.page_count)
            folder = ctx.out_dir_for(f) / f"{Path(f).stem} (картинки)"
            folder.mkdir(exist_ok=True)
            for k, pi in enumerate(pages):
                ctx.progress(k, len(pages))
                pix = d[pi].get_pixmap(dpi=dpi)
                dst = folder / f"{Path(f).stem}_стр{pi + 1:03d}{ext}"
                if ext == ".jpg":
                    pix.save(dst, jpg_quality=90)
                else:
                    pix.save(dst)
                outs.append(str(dst))
        ctx.log(f"{Path(f).name}: {len(pages)} картинок в папке «{folder.name}»")
    return outs


register_tool(Tool(
    "pdf_to_images", "convert", "PDF → картинки",
    "Сохраняет страницы PDF как PNG или JPG.",
    run_pdf_to_images, inputs=".pdf",
    params=[Param("format", "Формат", "choice", "PNG", ["PNG", "JPG"]),
            Param("dpi", "Качество (DPI)", "int", 150, help="96 экран, 150 обычно, 300 для печати"),
            Param("pages", "Страницы", "pages", "")],
    emoji="🖼", keywords="пдф в jpg png картинки",
))


# ---------------------------------------------------------------- любой → любой

ANY_FORMATS = ["pdf", "docx", "doc", "odt", "rtf", "txt", "html", "xlsx", "xls", "ods", "csv", "pptx", "odp"]


def run_any(ctx: RunContext) -> list[str]:
    fmt = ctx.p("target", "docx")
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        dst = ctx.out_path(f, "", "." + fmt)
        oe.convert_any(f, fmt, dst, ctx.log)
        outs.append(str(dst))
        ctx.log(f"Готово: {dst.name}")
    return outs


register_tool(Tool(
    "office_any", "convert", "Любой формат → любой",
    "Офисные форматы между собой: DOC ↔ DOCX, ODT, RTF, HTML, TXT, XLS ↔ XLSX, ODS, CSV, PPT ↔ PPTX, ODP, PDF.",
    run_any, inputs=OFFICE_IN,
    params=[Param("target", "В какой формат", "choice", "docx", ANY_FORMATS)],
    emoji="🔁", keywords="doc docx odt rtf html txt xls ods pptx odp формат",
))


# ---------------------------------------------------------------- Word ↔ TXT, Excel ↔ CSV

def run_word_to_txt(ctx: RunContext) -> list[str]:
    from .textio import extract_text
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        dst = ctx.out_path(f, "", ".txt")
        dst.write_text(extract_text(f, limit=None), "utf-8")
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)} TXT")
    return outs


register_tool(Tool(
    "to_txt", "convert", "Текст из документа → TXT",
    "Достаёт весь текст из Word, PDF, Excel, PowerPoint в обычный .txt.",
    run_word_to_txt, inputs=".docx .pdf .xlsx .pptx .txt .md .csv .html .htm .rtf .odt .doc",
    emoji="🔤", keywords="текст txt вытащить",
))


def run_txt_to_word(ctx: RunContext) -> list[str]:
    from docx import Document
    from docx.shared import Pt
    from .textio import read_text_file
    outs = []
    for f in ctx.files:
        doc = Document()
        st = doc.styles["Normal"]
        st.font.name = ctx.p("font", "Times New Roman")
        st.font.size = Pt(int(ctx.p("size", 14)))
        for line in read_text_file(f).splitlines():
            doc.add_paragraph(line)
        dst = ctx.out_path(f, "", ".docx")
        doc.save(dst)
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)} DOCX")
    return outs


register_tool(Tool(
    "txt_to_word", "convert", "TXT → Word",
    "Делает документ Word из текстового файла с выбранным шрифтом.",
    run_txt_to_word, inputs=".txt .md .csv .log",
    params=[Param("font", "Шрифт", "choice", "Times New Roman", ["Times New Roman", "Arial", "Calibri", "Segoe UI"]),
            Param("size", "Размер", "int", 14)],
    emoji="📝", keywords="текст в ворд docx",
))


def run_excel_csv(ctx: RunContext) -> list[str]:
    from openpyxl import Workbook, load_workbook
    from .textio import read_text_file
    outs = []
    delim = {"Точка с запятой (;)": ";", "Запятая (,)": ",", "Табуляция": "\t"}[ctx.p("delim", "Точка с запятой (;)")]
    for f in ctx.files:
        ext = Path(f).suffix.lower()
        if ext in (".xlsx", ".xlsm"):
            wb = load_workbook(f, data_only=True, read_only=True)
            for ws in wb.worksheets:
                suffix = "" if len(wb.worksheets) == 1 else f" ({ws.title})"
                dst = ctx.out_path(f, suffix, ".csv")
                with open(dst, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh, delimiter=delim)
                    for r in ws.iter_rows(values_only=True):
                        w.writerow(["" if v is None else v for v in r])
                outs.append(str(dst))
        elif ext in (".csv", ".tsv", ".txt"):
            text = read_text_file(f)
            sample = text[:5000]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
                d = dialect.delimiter
            except Exception:
                d = delim
            wb = Workbook()
            ws = wb.active
            from .tools_convert import _num as num
            for row in csv.reader(text.splitlines(), delimiter=d):
                ws.append([num(v) for v in row])
            dst = ctx.out_path(f, "", ".xlsx")
            wb.save(dst)
            outs.append(str(dst))
        else:
            raise UserError(f"{Path(f).name}: нужен .xlsx или .csv")
    ctx.log(f"Готово: {len(outs)} файлов")
    return outs


register_tool(Tool(
    "excel_csv", "convert", "Excel ↔ CSV",
    "XLSX в CSV (каждый лист отдельно) и CSV в XLSX. Разделитель CSV угадывается сам.",
    run_excel_csv, inputs=".xlsx .xlsm .csv .tsv .txt",
    params=[Param("delim", "Разделитель для CSV", "choice", "Точка с запятой (;)",
                  ["Точка с запятой (;)", "Запятая (,)", "Табуляция"])],
    emoji="📊", keywords="csv xlsx таблица",
))
