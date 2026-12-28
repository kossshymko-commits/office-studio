"""Чтение .docx в редактор и сохранение документа редактора обратно в .docx."""
from __future__ import annotations

import base64
import tempfile
import uuid
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QUrl
from PySide6.QtGui import (QImage, QTextBlock, QTextCharFormat, QTextDocument, QTextFormat, QTextFrame,
                           QTextListFormat, QTextTable)

STYLE_MAP = """
p[style-name='Title'] => h1:fresh
p[style-name='Subtitle'] => h2:fresh
p[style-name='Заголовок'] => h1:fresh
p[style-name='Название'] => h1:fresh
"""


def docx_to_html(path: str, img_dir: Path) -> tuple[str, list[str]]:
    """docx → HTML для QTextEdit. Картинки кладём в img_dir. Возвращает (html, предупреждения)."""
    import mammoth

    def conv_image(image):
        ext = (image.content_type or "image/png").split("/")[-1].replace("jpeg", "jpg")
        name = img_dir / f"img_{uuid.uuid4().hex[:8]}.{ext}"
        with image.open() as src:
            name.write_bytes(src.read())
        return {"src": QUrl.fromLocalFile(str(name)).toString()}

    with open(path, "rb") as fh:
        res = mammoth.convert_to_html(fh, style_map=STYLE_MAP, convert_image=mammoth.images.img_element(conv_image))
    html = ("<style>table{border-collapse:collapse} td,th{border:1px solid #888;padding:4px}</style>" + res.value)
    return html, [m.message for m in res.messages][:10]


def read_header_footer(path: str) -> tuple[str, str]:
    try:
        from docx import Document
        d = Document(path)
        s = d.sections[0]
        h = "\n".join(p.text for p in s.header.paragraphs).strip()
        f = "\n".join(p.text for p in s.footer.paragraphs).strip()
        return h, f
    except Exception:
        return "", ""


# ---------------------------------------------------------------- сохранение

def _image_bytes(doc: QTextDocument, name: str) -> bytes | None:
    url = QUrl(name)
    res = doc.resource(QTextDocument.ImageResource, url)
    img = None
    if isinstance(res, QImage):
        img = res
    elif res is not None and hasattr(res, "toImage"):
        img = res.toImage()
    if (img is None or img.isNull()) and url.isLocalFile():
        p = Path(url.toLocalFile())
        if p.exists():
            return p.read_bytes()
    if (img is None or img.isNull()) and name.startswith("data:image"):
        return base64.b64decode(name.split(",", 1)[1])
    if img is None or img.isNull():
        p = Path(name)
        return p.read_bytes() if p.exists() else None
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba.data())


def _apply_run(run, cf: QTextCharFormat):
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_COLOR_INDEX
    if cf.fontWeight() >= 600:
        run.bold = True
    if cf.fontItalic():
        run.italic = True
    if cf.fontUnderline():
        run.underline = True
    if cf.fontStrikeOut():
        run.font.strike = True
    fams = cf.fontFamilies()
    if fams:
        fam = fams[0] if isinstance(fams, (list, tuple)) else str(fams)
        if fam:
            run.font.name = str(fam)
    if cf.fontPointSize() > 0:
        run.font.size = Pt(cf.fontPointSize())
    if cf.hasProperty(QTextCharFormat.ForegroundBrush):
        c = cf.foreground().color()
        if c.isValid() and (c.red(), c.green(), c.blue()) != (0, 0, 0):
            run.font.color.rgb = RGBColor(c.red(), c.green(), c.blue())
    if cf.hasProperty(QTextCharFormat.BackgroundBrush):
        c = cf.background().color()
        if c.isValid() and c.alpha() > 0 and c.lightness() < 250:
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    va = cf.verticalAlignment()
    if va == QTextCharFormat.AlignSuperScript:
        run.font.superscript = True
    elif va == QTextCharFormat.AlignSubScript:
        run.font.subscript = True


def _fill_paragraph(par, block: QTextBlock, qdoc: QTextDocument, max_img_w_cm: float = 16):
    from docx.shared import Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    al = block.blockFormat().alignment()
    if al & Qt.AlignHCenter:
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif al & Qt.AlignRight:
        par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    elif al & Qt.AlignJustify:
        par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        if frag.isValid():
            cf = frag.charFormat()
            if cf.isImageFormat():
                imf = cf.toImageFormat()
                data = _image_bytes(qdoc, imf.name())
                if data:
                    import io
                    w = imf.width()
                    width = Cm(min(max_img_w_cm, w / 37.8)) if w > 0 else None
                    try:
                        par.add_run().add_picture(io.BytesIO(data), width=width)
                    except Exception:
                        pass
            else:
                text = frag.text().replace("\u2028", "\n").replace("\ufffc", "")
                if text:
                    parts = text.split("\n")
                    for i, piece in enumerate(parts):
                        run = par.add_run(piece)
                        _apply_run(run, cf)
                        if i < len(parts) - 1:
                            run.add_break()
        it += 1


def _list_style(block: QTextBlock) -> str | None:
    lst = block.textList()
    if not lst:
        return None
    st = lst.format().style()
    numbered = st in (QTextListFormat.ListDecimal, QTextListFormat.ListLowerAlpha, QTextListFormat.ListUpperAlpha,
                      QTextListFormat.ListLowerRoman, QTextListFormat.ListUpperRoman)
    level = max(1, lst.format().indent())
    base = "List Number" if numbered else "List Bullet"
    return base if level == 1 else f"{base} {min(level, 3)}"


def _write_frame(container, frame: QTextFrame, qdoc: QTextDocument, in_cell: bool = False):
    from docx.enum.text import WD_BREAK
    it = frame.begin()
    first_in_cell = in_cell
    while not it.atEnd():
        child = it.currentFrame()
        if child is not None:
            if isinstance(child, QTextTable):
                _write_table(container, child, qdoc)
            else:
                _write_frame(container, child, qdoc, in_cell)
        else:
            block = it.currentBlock()
            if first_in_cell and container.paragraphs:
                par = container.paragraphs[0]
                first_in_cell = False
            else:
                hl = block.blockFormat().headingLevel()
                ls = _list_style(block)
                style = f"Heading {hl}" if 1 <= hl <= 6 else ls
                try:
                    par = container.add_paragraph(style=style) if style else container.add_paragraph()
                except KeyError:
                    par = container.add_paragraph()
            if bool(block.blockFormat().pageBreakPolicy() & QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore):
                par.add_run().add_break(WD_BREAK.PAGE)
            _fill_paragraph(par, block, qdoc)
        it += 1


def _write_table(container, table: QTextTable, qdoc: QTextDocument):
    rows, cols = table.rows(), table.columns()
    t = container.add_table(rows=rows, cols=cols)
    try:
        t.style = "Table Grid"
    except Exception:
        pass
    for r in range(rows):
        for c in range(cols):
            qcell = table.cellAt(r, c)
            if qcell.row() != r or qcell.column() != c:
                continue
            cell = t.cell(r, c)
            if qcell.rowSpan() > 1 or qcell.columnSpan() > 1:
                try:
                    cell = cell.merge(t.cell(r + qcell.rowSpan() - 1, c + qcell.columnSpan() - 1))
                except Exception:
                    pass
            it = qcell.begin()
            first = True
            while not it.atEnd():
                child = it.currentFrame()
                if child is None:
                    block = it.currentBlock()
                    par = cell.paragraphs[0] if first else cell.add_paragraph()
                    first = False
                    _fill_paragraph(par, block, qdoc, max_img_w_cm=16 / max(cols, 1))
                elif isinstance(child, QTextTable):
                    _write_table(cell, child, qdoc)
                it += 1


def save_docx(qdoc: QTextDocument, path: str, header: str = "", footer: str = "", page_numbers: bool = False,
              base_font: str = "", base_size: float = 0) -> None:
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    d = Document()
    if base_font or base_size:
        st = d.styles["Normal"]
        if base_font:
            st.font.name = base_font
            st.element.rPr.rFonts.set(qn("w:eastAsia"), base_font)
        if base_size:
            st.font.size = Pt(base_size)
    body = d
    # пустой первый абзац, который добавляет python-docx, не создаём: шаблон пуст
    _write_frame(body, qdoc.rootFrame(), qdoc)
    sec = d.sections[0]
    if header:
        sec.header.paragraphs[0].text = header
    if footer or page_numbers:
        p = sec.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if footer:
            p.add_run(footer + ("   " if page_numbers else ""))
        if page_numbers:
            run = p.add_run()
            for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
                if tag:
                    el = OxmlElement("w:fldChar")
                    el.set(qn("w:fldCharType"), tag)
                else:
                    el = OxmlElement("w:instrText")
                    el.set(qn("xml:space"), "preserve")
                    el.text = text
                run._r.append(el)
    d.save(path)


def new_temp_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="officestudio_"))
