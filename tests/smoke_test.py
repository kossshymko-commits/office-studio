"""Быстрая проверка всех инструментов без интерфейса. Запуск: python tests/smoke_test.py <рабочая_папка>"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication
_app = QGuiApplication([])
from officestudio import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan, tools_files, tools_data, tools_media, tools_books, tools_print, tools_proof, tools_lang  # noqa
from officestudio.core import TOOLS, RunContext, coerce_params, parse_pages
from officestudio import office_engine


def make_samples(d: Path):
    from docx import Document
    from openpyxl import Workbook
    from PIL import Image, ImageDraw
    import pymupdf
    doc = Document()
    doc.add_heading("Договор поставки", 1)
    doc.add_paragraph("Привет, это тестовый документ. Сумма 1 500 рублей.")
    t = doc.add_table(rows=3, cols=3)
    for r in range(3):
        for c in range(3):
            t.cell(r, c).text = f"{r}{c}"
    doc.save(d / "doc.docx")
    wb = Workbook(); ws = wb.active
    ws.append(["Товар", "Цена"]); ws.append(["Хлеб", 2.5]); ws.append(["Молоко", 3])
    wb.save(d / "table.xlsx")
    for i in range(2):
        im = Image.new("RGB", (800, 1100), (255, 255, 255))
        ImageDraw.Draw(im).rectangle([100, 100, 700, 300], fill=(200, 30 * i, 30))
        im.save(d / f"img{i}.jpg")
    pdf = pymupdf.open()
    for i in range(5):
        p = pdf.new_page()
        p.insert_htmlbox(pymupdf.Rect(50, 50, 550, 300), f"<h1>Страница {i+1}</h1><p>Текст на русском</p>"
                         "<table border=1><tr><td>А</td><td>1</td></tr><tr><td>Б</td><td>2</td></tr></table>")
        p.insert_image(pymupdf.Rect(50, 350, 550, 750), filename=str(d / "img0.jpg"))
    pdf.save(d / "five.pdf")
    (d / "note.txt").write_text("Строка один\nСтрока два", "utf-8")


def run(tid, files, **params):
    t = TOOLS[tid]
    ctx = RunContext(files=[str(f) for f in files], params=coerce_params(t, params), log=lambda m: print("   ", m))
    outs = t.run(ctx)
    for o in outs:
        assert Path(o).exists(), o
    print(f"OK {tid}: {len(outs)} -> {[Path(o).name for o in outs[:4]]}")
    return outs


def main():
    d = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
    d.mkdir(parents=True, exist_ok=True)
    make_samples(d)
    assert parse_pages("1-3,5", 10) == [0, 1, 2, 4]
    assert parse_pages("8-", 10) == [7, 8, 9]
    assert parse_pages("чётные", 4) == [1, 3]
    pdf = d / "five.pdf"
    run("pdf_merge", [pdf, pdf])
    run("pdf_split", [pdf], mode="По N страниц", n=2)
    run("pdf_rotate", [pdf], angle="90", pages="1-2")
    run("pdf_pages", [pdf], action="Удалить указанные", pages="2,4")
    run("pdf_compress", [pdf], level="Сильное (96 dpi)")
    prot = run("pdf_protect", [pdf], new_password="1234")
    run("pdf_unprotect", prot, password="1234")
    run("pdf_watermark", [pdf], text="ОБРАЗЕЦ")
    run("pdf_numbers", [pdf], format="Стр. {n} из {total}")
    run("pdf_extract_images", [pdf])
    run("pdf_extract_text", [pdf])
    run("pdf_info", [pdf], author="Тест")
    run("pdf_to_word", [pdf], pages="1-2")
    run("pdf_to_excel", [pdf])
    run("images_to_pdf", [d / "img0.jpg", d / "img1.jpg"])
    run("pdf_to_images", [pdf], pages="1", dpi=72)
    run("to_txt", [d / "doc.docx", d / "table.xlsx", pdf])
    run("txt_to_word", [d / "note.txt"])
    csvs = run("excel_csv", [d / "table.xlsx"])
    run("excel_csv", csvs)
    if office_engine.find_soffice() or office_engine.has_ms_office():
        run("office_to_pdf", [d / "doc.docx", d / "table.xlsx"], merge=True)
        run("office_any", [d / "doc.docx"], target="odt")
    else:
        print("SKIP office_to_pdf: нет LibreOffice/MS Office")
    # этап 2
    from officestudio.editors.formula import Evaluator
    data = {(0, 0): 10, (1, 0): 20}
    ev = Evaluator(lambda s, r, c: data.get((r, c)), None)
    assert ev.evaluate("=СУММ(A1:A2)") == 30
    assert ev.evaluate('=ЕСЛИ(A1>5;"да";"нет")') == "да"
    from officestudio.tools_office import ensure_builtin_templates, templates_dir
    ensure_builtin_templates()
    tpl = templates_dir() / "Договор оказания услуг.docx"
    assert tpl.exists()
    (d / "people.csv").write_text("Заказчик;Сумма\nООО Альфа;100\nИП Бета;200\n", "utf-8")
    run("mail_merge", [tpl, d / "people.csv"])
    run("slides_from_table", [d / "table.xlsx"])
    from officestudio.editors.sheet_editor import load_book, save_book
    b = load_book(str(d / "table.xlsx"))
    b.sheets[0].cells[(5, 1)] = "=СУММ(B2:B3)"
    save_book(b, str(d / "table2.xlsx"))
    assert load_book(str(d / "table2.xlsx")).sheets[0].cells[(5, 1)] == "=SUM(B2:B3)"
    print("ВСЁ ОК")


if __name__ == "__main__":
    main()
