"""Этап 5: электронные книги — EPUB, FB2, MOBI ↔ PDF, Word, TXT, и читалка."""
from __future__ import annotations

import base64
import html as htmlmod
import re
import tempfile
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from .core import Param, RunContext, Tool, UserError, find_font_file, register_tool

BOOK_IN = ".epub .fb2 .fbz .mobi .azw3 .azw"
TEXT_IN = ".docx .txt .md .html .htm .odt .rtf .doc .pdf"


class Book:
    def __init__(self, title: str = "", author: str = ""):
        self.title = title
        self.author = author
        self.chapters: list[tuple[str, str]] = []   # (заголовок, HTML-фрагмент)
        self.images: dict[str, bytes] = {}          # имя → данные
        self.cover: str | None = None

    def html(self) -> str:
        parts = []
        for i, (t, body) in enumerate(self.chapters):
            parts.append(f'<a name="ch{i}"></a>' + body)
        return "\n".join(parts)


def _clean_xhtml(x: str) -> str:
    x = re.sub(r"(?is)<\?xml.*?\?>|<!DOCTYPE.*?>", "", x)
    m = re.search(r"(?is)<body[^>]*>(.*)</body>", x)
    body = m.group(1) if m else x
    body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", body)
    return body


# ============================================================== чтение

def read_epub(path: str) -> Book:
    from lxml import etree
    z = zipfile.ZipFile(path)
    cont = etree.fromstring(z.read("META-INF/container.xml"))
    opf_path = cont.xpath("//*[local-name()='rootfile']/@full-path")[0]
    opf = etree.fromstring(z.read(opf_path))
    base = PurePosixPath(opf_path).parent
    ns = lambda tag: f"//*[local-name()='{tag}']"
    title = (opf.xpath(ns("title") + "/text()") or [Path(path).stem])[0]
    author = (opf.xpath(ns("creator") + "/text()") or [""])[0]
    b = Book(title.strip(), author.strip())
    manifest = {it.get("id"): it for it in opf.xpath(ns("item"))}
    for it in manifest.values():
        mt = it.get("media-type", "")
        if mt.startswith("image/"):
            p = str(base / it.get("href"))
            try:
                b.images[PurePosixPath(it.get("href")).name] = z.read(p)
            except KeyError:
                pass
            if "cover" in (it.get("id", "") + it.get("properties", "")).lower():
                b.cover = PurePosixPath(it.get("href")).name
    for ref in opf.xpath(ns("itemref")):
        it = manifest.get(ref.get("idref"))
        if it is None or "html" not in it.get("media-type", ""):
            continue
        p = str(base / it.get("href"))
        try:
            raw = z.read(p).decode("utf-8", "replace")
        except KeyError:
            continue
        body = _clean_xhtml(raw)
        body = re.sub(r'(?i)(src|xlink:href|href)="([^"]+\.(?:jpe?g|png|gif|svg|webp))"',
                      lambda m: f'{m.group(1)}="{PurePosixPath(m.group(2)).name}"', body)
        tm = re.search(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>", body) or re.search(r"(?is)<title>(.*?)</title>", raw)
        t = re.sub(r"<[^>]+>", "", tm.group(1)).strip() if tm else f"Глава {len(b.chapters) + 1}"
        if re.sub(r"<[^>]+>|\s", "", body):
            b.chapters.append((t[:120], body))
    return b


def read_fb2(path: str) -> Book:
    from lxml import etree
    data = Path(path).read_bytes()
    if path.lower().endswith(".fbz") or data[:2] == b"PK":
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".fb2"))
            data = z.read(name)
    root = etree.fromstring(data, etree.XMLParser(recover=True, huge_tree=True))
    L = lambda el: etree.QName(el).localname
    ti = root.xpath("//*[local-name()='title-info']")
    title = "".join(ti[0].xpath(".//*[local-name()='book-title']//text()")).strip() if ti else Path(path).stem
    au = ti[0].xpath(".//*[local-name()='author']") if ti else []
    author = ", ".join(" ".join(" ".join(a.xpath(".//*[local-name()='first-name' or local-name()='last-name']"
                                                  "//text()")).split()) for a in au[:2]).strip(", ")
    b = Book(title or Path(path).stem, author)
    for bn in root.xpath("//*[local-name()='binary']"):
        try:
            b.images[bn.get("id")] = base64.b64decode(bn.text or "")
        except Exception:
            pass
    cov = root.xpath("//*[local-name()='coverpage']//*[local-name()='image']")
    if cov:
        href = next((v for k, v in cov[0].attrib.items() if k.endswith("href")), "")
        b.cover = href.lstrip("#") or None

    def conv(el, depth=1) -> str:
        tag = L(el)
        inner = htmlmod.escape(el.text or "") + "".join(conv(c, depth + (tag == "section")) +
                                                       htmlmod.escape(c.tail or "") for c in el)
        if tag == "p":
            return f"<p>{inner}</p>"
        if tag == "title":
            return f"<h{min(3, depth)}>{re.sub(r'</?p>', ' ', inner).strip()}</h{min(3, depth)}>"
        if tag in ("emphasis",):
            return f"<i>{inner}</i>"
        if tag == "strong":
            return f"<b>{inner}</b>"
        if tag == "empty-line":
            return "<br/>"
        if tag == "epigraph":
            return f"<blockquote><i>{inner}</i></blockquote>"
        if tag in ("poem", "stanza"):
            return f"<div class='poem'>{inner}</div>"
        if tag == "v":
            return f"{inner}<br/>"
        if tag == "image":
            href = next((v for k, v in el.attrib.items() if k.endswith("href")), "").lstrip("#")
            return f'<p><img src="{href}"/></p>' if href in b.images else ""
        if tag == "a":
            return inner
        if tag == "subtitle":
            return f"<p style='text-align:center'><b>{inner}</b></p>"
        return inner

    bodies = [x for x in root.xpath("//*[local-name()='body']") if x.get("name") != "notes"]
    for body in bodies:
        secs = [c for c in body if L(c) == "section"]
        if not secs:
            secs = [body]
        for s in secs:
            t = "".join(s.xpath("./*[local-name()='title']//text()")).strip() or f"Глава {len(b.chapters) + 1}"
            b.chapters.append((t[:120], conv(s)))
    notes = [x for x in root.xpath("//*[local-name()='body']") if x.get("name") == "notes"]
    if notes:
        b.chapters.append(("Примечания", conv(notes[0])))
    return b


def read_mobi(path: str) -> Book:
    try:
        import mobi
    except Exception:
        raise UserError("Модуль для MOBI не найден.")
    tmp, out = mobi.extract(path)
    out = str(out)
    if out.lower().endswith(".epub"):
        return read_epub(out)
    raw = Path(out).read_text("utf-8", errors="replace")
    b = Book(Path(path).stem)
    for img in Path(tmp).rglob("*"):
        if img.suffix.lower() in (".jpg", ".jpeg", ".png", ".gif"):
            b.images[img.name] = img.read_bytes()
    body = _clean_xhtml(raw)
    body = re.sub(r'(?i)src="([^"]+)"', lambda m: f'src="{PurePosixPath(m.group(1)).name}"', body)
    parts = re.split(r"(?i)<mbp:pagebreak\s*/?>", body)
    for i, part in enumerate(parts):
        if re.sub(r"<[^>]+>|\s", "", part):
            tm = re.search(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>", part)
            b.chapters.append(((re.sub(r"<[^>]+>", "", tm.group(1)).strip() if tm else f"Часть {i + 1}")[:120], part))
    return b


def read_text_doc(path: str) -> Book:
    """Word, TXT, Markdown, HTML, PDF → книга (главы по заголовкам)."""
    p = Path(path)
    ext = p.suffix.lower()
    b = Book(p.stem)
    if ext in (".docx",):
        import mammoth
        with open(path, "rb") as f:
            res = mammoth.convert_to_html(f, convert_image=mammoth.images.img_element(
                lambda img: _mammoth_img(img, b)))
        html = res.value
    elif ext in (".html", ".htm"):
        from .textio import read_text_file
        html = _clean_xhtml(read_text_file(path))
    else:
        from .textio import extract_text
        txt = extract_text(path, None)
        txt = re.sub(r"--- (Страница|Слайд|Лист) .*? ---\n?", "", txt)
        if ext == ".md":
            lines = []
            for ln in txt.splitlines():
                m = re.match(r"(#{1,3})\s+(.*)", ln)
                lines.append(f"<h{len(m.group(1))}>{htmlmod.escape(m.group(2))}</h{len(m.group(1))}>" if m
                             else (f"<p>{htmlmod.escape(ln)}</p>" if ln.strip() else ""))
            html = "\n".join(lines)
        else:
            paras = [x.strip() for x in re.split(r"\n\s*\n|\n(?=\s{2,}|\t)", txt) if x.strip()]
            out = []
            for para in paras:
                one = re.sub(r"\s*\n\s*", " ", para)
                if len(one) < 80 and re.match(r"(?i)(глава|часть|chapter|раздел)\b|\d+\.?\s+[А-ЯA-Z]", one):
                    out.append(f"<h2>{htmlmod.escape(one)}</h2>")
                else:
                    out.append(f"<p>{htmlmod.escape(one)}</p>")
            html = "\n".join(out)
    pieces = re.split(r"(?i)(?=<h[12][^>]*>)", html)
    for i, piece in enumerate(pieces):
        if not re.sub(r"<[^>]+>|\s", "", piece):
            continue
        tm = re.search(r"(?is)<h[12][^>]*>(.*?)</h[12]>", piece)
        t = re.sub(r"<[^>]+>", "", tm.group(1)).strip() if tm else (p.stem if i == 0 else f"Часть {i + 1}")
        b.chapters.append((t[:120], piece))
    if not b.chapters:
        raise UserError(f"{p.name}: текста не нашлось.")
    if ext == ".docx":       # название и автор из свойств документа, иначе — заголовок первой главы
        try:
            from docx import Document
            cp = Document(path).core_properties
            if (cp.title or "").strip():
                b.title = cp.title.strip()
            elif len(b.chapters) == 1:
                b.title = b.chapters[0][0] or b.title
            if (cp.author or "").strip() and cp.author.strip().lower() not in ("python-docx", "user", "пользователь"):
                b.author = cp.author.strip()
        except Exception:
            pass
    return b


def _mammoth_img(img, b: Book):
    with img.open() as f:
        data = f.read()
    name = f"img{len(b.images) + 1}.{(img.content_type or 'image/png').split('/')[-1].replace('jpeg', 'jpg')}"
    b.images[name] = data
    return {"src": name}


def read_any(path: str) -> Book:
    ext = Path(path).suffix.lower()
    if ext == ".epub":
        return read_epub(path)
    if ext in (".fb2", ".fbz"):
        return read_fb2(path)
    if ext in (".mobi", ".azw", ".azw3"):
        return read_mobi(path)
    return read_text_doc(path)


# ============================================================== запись

CSS = """body{font-family:'Book',serif;font-size:11pt;line-height:1.45;text-align:justify}
h1,h2,h3{font-family:'Book',sans-serif;text-align:center;margin:1.2em 0 .8em}
p{margin:0 0 .35em 0;text-indent:1.2em} blockquote{margin:.5em 2em;font-style:italic}
img{max-width:100%} .poem{margin:.5em 2em}"""


def write_pdf(b: Book, dst: Path, page: str = "A5") -> None:
    import pymupdf
    font = find_font_file()
    arch = pymupdf.Archive()
    css = CSS
    if font:
        arch.add(Path(font).read_bytes(), "book.ttf")
        css = "@font-face{font-family:'Book';src:url(book.ttf);}\n" + CSS
    for name, data in b.images.items():
        arch.add(data, name)
    head = (f"<div style='margin-top:30%'><h1>{htmlmod.escape(b.title)}</h1>" +
            (f"<p style='text-align:center;text-indent:0'>{htmlmod.escape(b.author)}</p>" if b.author else "") + "</div>")
    rect = pymupdf.paper_rect(page.lower())
    inner = rect + (36, 40, -36, -40)
    writer = pymupdf.DocumentWriter(str(dst))
    pages = 0
    # каждая глава с новой страницы: отдельная «история» на главу
    for html in [head] + [re.sub(r"(?is)<svg.*?</svg>", "", body) for _, body in b.chapters]:
        story = pymupdf.Story(html=html, user_css=css, archive=arch)
        more = True
        while more:
            dev = writer.begin_page(rect)
            more, filled = story.place(inner)
            story.draw(dev)
            writer.end_page()
            pages += 1
            if more and (filled.is_empty or filled.height < 1) or pages > 20000:
                break       # что-то не помещается на страницу — не зацикливаемся
    writer.close()
    # номера страниц
    with pymupdf.open(str(dst)) as d:
        for i, pg in enumerate(d):
            if i:
                pg.insert_text((rect.width / 2 - 6, rect.height - 18), str(i + 1), fontsize=8, color=(0.4, 0.4, 0.4))
        d.saveIncr()


def write_docx(b: Book, dst: Path) -> None:
    from docx import Document
    from docx.shared import Pt, Inches
    import io
    doc = Document()
    doc.styles["Normal"].font.size = Pt(12)
    doc.add_heading(b.title, 0)
    if b.author:
        doc.add_paragraph(b.author)
    for ci, (t, body) in enumerate(b.chapters):
        for m in re.finditer(r"(?is)<(h[1-3]|p|blockquote|div)[^>]*>(.*?)</\1>|<img[^>]*src=\"([^\"]+)\"", body):
            if m.group(3):
                data = b.images.get(m.group(3))
                if data:
                    try:
                        doc.add_picture(io.BytesIO(data), width=Inches(4.5))
                    except Exception:
                        pass
                continue
            tag, inner = m.group(1).lower(), m.group(2)
            if "<img" in inner:
                for im in re.findall(r'src="([^"]+)"', inner):
                    if b.images.get(im):
                        try:
                            doc.add_picture(io.BytesIO(b.images[im]), width=Inches(4.5))
                        except Exception:
                            pass
            text = htmlmod.unescape(re.sub(r"<br\s*/?>", "\n", inner))
            plain = re.sub(r"<[^>]+>", "", text).strip()
            if not plain:
                continue
            if tag.startswith("h"):
                doc.add_heading(plain, int(tag[1]))
            else:
                para = doc.add_paragraph()
                for part in re.split(r"(<(?:b|strong|i|em)>.*?</(?:b|strong|i|em)>)", text):
                    mm = re.match(r"<(b|strong|i|em)>(.*?)</\1>", part, re.S)
                    run = para.add_run(re.sub(r"<[^>]+>", "", mm.group(2) if mm else part))
                    if mm:
                        run.bold = mm.group(1) in ("b", "strong")
                        run.italic = mm.group(1) in ("i", "em")
                if tag == "blockquote":
                    para.paragraph_format.left_indent = Inches(0.6)
    doc.save(dst)


def write_txt(b: Book, dst: Path) -> None:
    out = [b.title, b.author, ""]
    for t, body in b.chapters:
        txt = re.sub(r"(?i)</(p|h\d|div|blockquote)>|<br\s*/?>", "\n", body)
        out.append(htmlmod.unescape(re.sub(r"<[^>]+>", "", txt)).strip())
        out.append("")
    dst.write_text("\n".join(out), "utf-8")


def _xhtml(title: str, body: str) -> str:
    body = re.sub(r"<br>", "<br/>", body)
    body = re.sub(r"<img([^>]*?)(?<!/)>", r"<img\1/>", body)
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" '
            f'xml:lang="ru"><head><title>{htmlmod.escape(title)}</title><link rel="stylesheet" href="style.css" '
            f'type="text/css"/></head><body>{body}</body></html>')


def write_epub(b: Book, dst: Path) -> None:
    uid = f"urn:uuid:{uuid.uuid4()}"
    with zipfile.ZipFile(dst, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:'
                   'tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" '
                   'media-type="application/oebps-package+xml"/></rootfiles></container>', zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/style.css", CSS.replace("'Book',", ""), zipfile.ZIP_DEFLATED)
        items, spine, nav = [], [], []
        for i, (t, body) in enumerate(b.chapters, 1):
            fn = f"ch{i:03d}.xhtml"
            # проверка, что XHTML читается; иначе превращаем в простой текст
            x = _xhtml(t, body)
            try:
                from lxml import etree
                etree.fromstring(x.encode("utf-8"))
            except Exception:
                txt = htmlmod.escape(re.sub(r"<[^>]+>", "\n", body))
                x = _xhtml(t, "".join(f"<p>{ln}</p>" for ln in txt.split("\n") if ln.strip()))
            z.writestr(f"OEBPS/{fn}", x, zipfile.ZIP_DEFLATED)
            items.append(f'<item id="c{i}" href="{fn}" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="c{i}"/>')
            nav.append(f'<li><a href="{fn}">{htmlmod.escape(t)}</a></li>')
        for k, (name, data) in enumerate(b.images.items()):
            ext = Path(name).suffix.lower().lstrip(".") or "png"
            mt = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif",
                  "svg": "image/svg+xml", "webp": "image/webp"}.get(ext, "image/png")
            z.writestr(f"OEBPS/{name}", data, zipfile.ZIP_DEFLATED)
            prop = ' properties="cover-image"' if name == b.cover else ""
            items.append(f'<item id="img{k}" href="{htmlmod.escape(name)}" media-type="{mt}"{prop}/>')
        z.writestr("OEBPS/nav.xhtml", '<?xml version="1.0" encoding="utf-8"?><!DOCTYPE html><html xmlns="http://www.w3.'
                   'org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Оглавление</title></head>'
                   f'<body><nav epub:type="toc"><h1>Оглавление</h1><ol>{"".join(nav)}</ol></nav></body></html>',
                   zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/'
                   'opf" version="3.0" unique-identifier="uid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                   f'<dc:identifier id="uid">{uid}</dc:identifier><dc:title>{htmlmod.escape(b.title)}</dc:title>'
                   f'<dc:creator>{htmlmod.escape(b.author or "")}</dc:creator><dc:language>ru</dc:language>'
                   '<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata><manifest>'
                   '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
                   '<item id="css" href="style.css" media-type="text/css"/>' + "".join(items) +
                   '</manifest><spine>' + "".join(spine) + '</spine></package>', zipfile.ZIP_DEFLATED)


def write_fb2(b: Book, dst: Path) -> None:
    def para(body: str) -> str:
        out = []
        for m in re.finditer(r"(?is)<(h[1-3]|p|blockquote)[^>]*>(.*?)</\1>", body):
            txt = htmlmod.escape(htmlmod.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip())
            if txt:
                out.append(f"<subtitle>{txt}</subtitle>" if m.group(1).startswith("h") else f"<p>{txt}</p>")
        return "".join(out) or "<empty-line/>"
    def strip_title(t: str, body: str) -> str:
        m = re.match(r"(?is)\s*(<a[^>]*></a>)?\s*<h[1-3][^>]*>(.*?)</h[1-3]>", body)
        if m and re.sub(r"<[^>]+>|\s", "", m.group(2)) == re.sub(r"\s", "", t):
            return body[m.end():]
        return body
    secs = "".join(f"<section><title><p>{htmlmod.escape(t)}</p></title>{para(strip_title(t, body))}</section>"
                   for t, body in b.chapters)
    first, _, last = (b.author or "").partition(" ")
    dst.write_text('<?xml version="1.0" encoding="utf-8"?>\n<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/'
                   '2.0" xmlns:l="http://www.w3.org/1999/xlink"><description><title-info><genre>prose</genre><author>'
                   f'<first-name>{htmlmod.escape(first)}</first-name><last-name>{htmlmod.escape(last)}</last-name>'
                   f'</author><book-title>{htmlmod.escape(b.title)}</book-title><lang>ru</lang></title-info>'
                   f'</description><body>{secs}</body></FictionBook>', "utf-8")


FORMATS = ["PDF (A5, как книга)", "PDF (A4)", "Word", "EPUB", "FB2", "TXT"]


def run_ebook(ctx: RunContext) -> list[str]:
    fmt = ctx.p("format", "PDF (A5, как книга)")
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        b = read_any(f)
        if ctx.p("title", ""):
            b.title = ctx.p("title")
        if ctx.p("author", ""):
            b.author = ctx.p("author")
        ext = {"Word": ".docx", "EPUB": ".epub", "FB2": ".fb2", "TXT": ".txt"}.get(fmt, ".pdf")
        dst = ctx.out_path(f, "", ext)
        if Path(f).suffix.lower() == ext:
            dst = ctx.out_path(f, " (новый)", ext)
        if ext == ".pdf":
            write_pdf(b, dst, "A4" if "A4" in fmt else "A5")
        elif ext == ".docx":
            write_docx(b, dst)
        elif ext == ".epub":
            write_epub(b, dst)
        elif ext == ".fb2":
            write_fb2(b, dst)
        else:
            write_txt(b, dst)
        ctx.log(f"✔ «{b.title}»{(' — ' + b.author) if b.author else ''}: глав {len(b.chapters)} → {dst.name}")
        outs.append(str(dst))
    return outs


register_tool(Tool("ebook_convert", "ebooks", "Электронные книги: конвертер",
                   "EPUB, FB2, MOBI в PDF (как книжные страницы), Word, TXT — и обратно: Word или текст в EPUB и FB2 "
                   "для читалок и телефона.",
                   run_ebook, inputs=BOOK_IN + " " + TEXT_IN,
                   params=[Param("format", "В какой формат", "choice", "PDF (A5, как книга)", FORMATS),
                           Param("title", "Название (пусто — из файла)", "text", ""),
                           Param("author", "Автор (пусто — из файла)", "text", "")],
                   emoji="📚", keywords="epub fb2 mobi книга электронная читалка kindle конвертировать"))


def _reader(files, main):
    from .win5 import ReaderWindow
    return ReaderWindow(files, main)


register_tool(Tool("ebook_reader", "ebooks", "Читалка книг",
                   "Читает EPUB, FB2, MOBI, Word и TXT: оглавление, размер шрифта, светлая, тёмная и «бумажная» тема, "
                   "закладка — открывается там, где остановился.",
                   lambda ctx: [], inputs=BOOK_IN + " .docx .txt .md", needs_files=False, window="custom", factory=_reader,
                   emoji="📖", keywords="читать книгу читалка epub fb2 открыть книгу"))
