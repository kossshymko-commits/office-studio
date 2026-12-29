"""Этап 3: распознавание текста, картинки, QR и штрихкоды, подпись и печать на страницах."""
from __future__ import annotations

import io
import os
from pathlib import Path

from .core import (
    Param, RunContext, Tool, UserError, app_data_dir, parse_pages, register_tool, resource_dir,
)

IMG_IN = ".jpg .jpeg .png .bmp .gif .tif .tiff .webp .heic .heif"
SCAN_IN = IMG_IN + " .pdf"


def tessdata_dir() -> str:
    for d in (resource_dir() / "assets" / "tessdata", Path("/usr/share/tesseract-ocr/5/tessdata"),
              Path("/usr/share/tesseract-ocr/4.00/tessdata"), Path(r"C:\Program Files\Tesseract-OCR\tessdata")):
        if (d / "rus.traineddata").exists() or (d / "eng.traineddata").exists():
            return str(d)
    raise UserError("Не нашёл языковые файлы распознавания. Переустанови программу или выбери распознавание через ИИ.")


def open_image(path: str):
    from PIL import Image, ImageOps
    if Path(path).suffix.lower() in (".heic", ".heif"):
        try:
            import pillow_heif  # type: ignore
            pillow_heif.register_heif_opener()
        except Exception:
            raise UserError("Для HEIC нужен модуль pillow-heif.")
    im = Image.open(path)
    try:
        im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    return im


def _pixmaps(path: str, dpi: int = 300, pages: str = ""):
    """Отдаёт картинки страниц: из PDF — отрисованные страницы, из фото — саму фотографию."""
    import pymupdf
    if Path(path).suffix.lower() == ".pdf":
        with pymupdf.open(path) as d:
            for i in parse_pages(pages, d.page_count):
                yield i, d[i].get_pixmap(dpi=dpi)
    else:
        im = open_image(path).convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "PNG")
        yield 0, pymupdf.Pixmap(buf.getvalue())


def _prep(pix, enhance: bool):
    """Улучшение скана: серый, выравнивание контраста. Возвращает Pixmap."""
    if not enhance:
        return pix
    import pymupdf
    import numpy as np
    import cv2
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    gray = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2GRAY) if pix.n >= 3 else arr[:, :, 0]
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    # распознавание во встроенном движке работает только с цветной (RGB) картинкой
    rgb = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
    ok, png = cv2.imencode(".png", rgb)
    out = pymupdf.Pixmap(png.tobytes())
    try:
        out.set_dpi(pix.xres or 300, pix.yres or 300)
    except Exception:
        pass
    return out


LANGS = {"Русский + английский": "rus+eng", "Русский": "rus", "Английский": "eng"}


def run_ocr(ctx: RunContext) -> list[str]:
    import pymupdf
    out_kind = ctx.p("output", "PDF с поиском")
    engine = ctx.p("engine", "Встроенный (без интернета)")
    lang = LANGS.get(ctx.p("lang"), "rus+eng")
    outs = []
    for f in ctx.files:
        pages_text: list[str] = []
        pdf = pymupdf.open()
        items = list(_pixmaps(f, int(ctx.p("dpi", 300)), ctx.p("pages", "")))
        for k, (pi, pix) in enumerate(items):
            ctx.progress(k, len(items))
            ctx.log(f"{Path(f).name}: страница {pi + 1}…")
            if engine.startswith("ИИ"):
                from . import ai
                text = ai.vision(pix.tobytes("png"), "Распознай весь текст на картинке. Сохрани абзацы и порядок. "
                                                    "Таблицы выведи строками через |. Выдай только текст.")
                pages_text.append(text.strip())
                if out_kind == "PDF с поиском":
                    page = pdf.new_page(width=pix.width * 72 / 300, height=pix.height * 72 / 300)
                    page.insert_image(page.rect, stream=pix.tobytes("jpg", jpg_quality=85))
                    page.insert_textbox(page.rect, text, fontsize=8, render_mode=3)  # невидимый текст для поиска
            else:
                # для PDF с поиском распознаём исходную картинку, чтобы страница выглядела как оригинал;
                # для Word и TXT — улучшенную (контрастнее, меньше ошибок)
                src = pix if out_kind == "PDF с поиском" else _prep(pix, ctx.p("enhance", True))
                b = src.pdfocr_tobytes(language=lang, tessdata=tessdata_dir())
                one = pymupdf.open("pdf", b)
                pages_text.append(one[0].get_text())
                if out_kind == "PDF с поиском":
                    pdf.insert_pdf(one)
        if out_kind == "PDF с поиском":
            dst = ctx.out_path(f, " (с текстом)", ".pdf")
            pdf.save(dst, garbage=3, deflate=True)
        elif out_kind == "Word":
            from docx import Document
            doc = Document()
            for i, t in enumerate(pages_text):
                if i:
                    doc.add_page_break()
                for para in t.split("\n\n"):
                    if para.strip():
                        doc.add_paragraph(para.replace("\n", " ").strip())
            dst = ctx.out_path(f, " (распознано)", ".docx")
            doc.save(dst)
        else:
            dst = ctx.out_path(f, " (распознано)", ".txt")
            dst.write_text("\n\n".join(pages_text), "utf-8")
        outs.append(str(dst))
        chars = sum(len(t.strip()) for t in pages_text)
        ctx.log(f"Готово: {dst.name}, распознано символов: {chars}")
        if chars < 10:
            ctx.log("Текста почти не нашлось. Попробуй DPI 400 или распознавание через ИИ.")
    return outs


register_tool(Tool("ocr", "ocr", "Распознать текст (скан → текст)",
                   "Скан или фото документа превращается в PDF с поиском, Word или TXT. Русский и английский. "
                   "Без интернета или через ИИ для рукописного и плохих фото.",
                   run_ocr, inputs=SCAN_IN,
                   params=[Param("output", "Что получить", "choice", "PDF с поиском", ["PDF с поиском", "Word", "TXT"]),
                           Param("lang", "Язык", "choice", "Русский + английский", list(LANGS)),
                           Param("engine", "Чем распознавать", "choice", "Встроенный (без интернета)",
                                 ["Встроенный (без интернета)", "ИИ (точнее, нужен ключ)"]),
                           Param("enhance", "Улучшить скан перед распознаванием", "bool", True),
                           Param("dpi", "Качество для PDF (DPI)", "int", 300),
                           Param("pages", "Страницы PDF", "pages", "")],
                   emoji="🔍", keywords="распознать скан фото текст ocr сканер"))


# ============================================================== картинки

IMG_FORMATS = ["JPG", "PNG", "WEBP", "BMP", "TIFF", "ICO", "PDF"]


def _save_img(im, dst: Path, fmt: str, quality: int = 90):
    fmt = fmt.upper()
    if fmt in ("JPG", "JPEG"):
        if im.mode in ("RGBA", "LA", "P"):
            from PIL import Image
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
            im = bg
        im.convert("RGB").save(dst, "JPEG", quality=quality, optimize=True, progressive=True)
    elif fmt == "PNG":
        im.save(dst, "PNG", optimize=True)
    elif fmt == "WEBP":
        im.save(dst, "WEBP", quality=quality, method=6)
    elif fmt == "ICO":
        im.convert("RGBA").save(dst, "ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    elif fmt == "PDF":
        im.convert("RGB").save(dst, "PDF", resolution=150)
    else:
        im.save(dst, fmt)


EXT = {"JPG": ".jpg", "PNG": ".png", "WEBP": ".webp", "BMP": ".bmp", "TIFF": ".tif", "ICO": ".ico", "PDF": ".pdf"}


def run_img_convert(ctx: RunContext) -> list[str]:
    fmt = ctx.p("format", "JPG")
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        im = open_image(f)
        dst = ctx.out_path(f, "", EXT[fmt])
        _save_img(im, dst, fmt, int(ctx.p("quality", 90)))
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)} в {fmt}")
    return outs


def run_img_compress(ctx: RunContext) -> list[str]:
    from .core import human_size
    q = int(ctx.p("quality", 75))
    max_side = int(ctx.p("max_side", 2000))
    fmt_choice = ctx.p("format", "Как было")
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        im = open_image(f)
        if max_side and max(im.size) > max_side:
            im.thumbnail((max_side, max_side))
        src_ext = Path(f).suffix.lower()
        fmt = fmt_choice if fmt_choice != "Как было" else \
            ("PNG" if src_ext == ".png" else "WEBP" if src_ext == ".webp" else "JPG")
        dst = ctx.out_path(f, " (сжато)", EXT[fmt])
        if fmt == "PNG":
            im = im.convert("RGBA").quantize(colors=256 if q >= 60 else 128, method=2) if q < 90 else im
        _save_img(im, dst, fmt, q)
        a, b = os.path.getsize(f), os.path.getsize(dst)
        ctx.log(f"{Path(f).name}: {human_size(a)} → {human_size(b)}")
        outs.append(str(dst))
    return outs


def run_img_resize(ctx: RunContext) -> list[str]:
    from PIL import Image
    mode = ctx.p("mode", "Процент")
    outs = []
    for f in ctx.files:
        im = open_image(f)
        w, h = im.size
        if mode == "Процент":
            k = max(1, int(ctx.p("percent", 50))) / 100
            size = (max(1, int(w * k)), max(1, int(h * k)))
        else:
            tw, th = int(ctx.p("width", 0)), int(ctx.p("height", 0))
            if tw and th and ctx.p("keep", True):
                k = min(tw / w, th / h)
                size = (int(w * k), int(h * k))
            elif tw and th:
                size = (tw, th)
            elif tw:
                size = (tw, int(h * tw / w))
            elif th:
                size = (int(w * th / h), th)
            else:
                raise UserError("Укажи ширину или высоту.")
        im = im.resize(size, Image.LANCZOS)
        dst = ctx.out_path(f, f" ({size[0]}×{size[1]})", Path(f).suffix.lower() if Path(f).suffix.lower() in
                           (".jpg", ".jpeg", ".png", ".webp", ".bmp") else ".png")
        _save_img(im, dst, {".jpg": "JPG", ".jpeg": "JPG", ".webp": "WEBP", ".bmp": "BMP"}.get(dst.suffix, "PNG"))
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


RATIOS = {"Квадрат 1:1": (1, 1), "4:3": (4, 3), "3:4": (3, 4), "16:9 (YouTube)": (16, 9), "9:16 (Shorts, сторис)": (9, 16),
          "3:2": (3, 2), "A4": (210, 297)}


def run_img_crop(ctx: RunContext) -> list[str]:
    import numpy as np
    from PIL import ImageChops, Image
    mode = ctx.p("mode", "Обрезать пустые края")
    outs = []
    for f in ctx.files:
        im = open_image(f)
        if mode == "Обрезать пустые края":
            rgb = im.convert("RGB")
            bg = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
            diff = ImageChops.add(ImageChops.difference(rgb, bg), ImageChops.difference(rgb, bg), 2.0, -20)
            box = diff.getbbox()
            if box:
                pad = int(ctx.p("pad", 10))
                box = (max(0, box[0] - pad), max(0, box[1] - pad), min(im.width, box[2] + pad), min(im.height, box[3] + pad))
                im = im.crop(box)
        else:
            rw, rh = RATIOS[mode]
            w, h = im.size
            if w / h > rw / rh:
                nw = int(h * rw / rh)
                im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
            else:
                nh = int(w * rh / rw)
                im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        ext = Path(f).suffix.lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            ext = ".png"
        if im.mode in ("RGBA", "LA", "P") and ext in (".jpg", ".jpeg"):
            ext = ".png"  # прозрачность в JPG не сохранится
        dst = ctx.out_path(f, " (обрезано)", ext)
        _save_img(im, dst, {".jpg": "JPG", ".jpeg": "JPG", ".webp": "WEBP"}.get(ext, "PNG"), 92)
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


def run_img_rotate(ctx: RunContext) -> list[str]:
    from PIL import Image
    act = ctx.p("action", "Повернуть на 90° вправо")
    outs = []
    for f in ctx.files:
        im = open_image(f)
        im = {"Повернуть на 90° вправо": lambda x: x.transpose(Image.ROTATE_270),
              "Повернуть на 90° влево": lambda x: x.transpose(Image.ROTATE_90),
              "Повернуть на 180°": lambda x: x.transpose(Image.ROTATE_180),
              "Отразить по горизонтали": lambda x: x.transpose(Image.FLIP_LEFT_RIGHT),
              "Отразить по вертикали": lambda x: x.transpose(Image.FLIP_TOP_BOTTOM)}[act](im)
        ext = Path(f).suffix.lower() if Path(f).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else ".png"
        dst = ctx.out_path(f, " (повёрнуто)", ext)
        _save_img(im, dst, {".jpg": "JPG", ".jpeg": "JPG", ".webp": "WEBP"}.get(ext, "PNG"))
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


def remove_background(im, strength: int = 5):
    """Убирает фон без интернета: алгоритм GrabCut, лучше всего для предмета или человека в центре кадра."""
    import cv2
    import numpy as np
    from PIL import Image
    rgb = np.array(im.convert("RGB"))
    h, w = rgb.shape[:2]
    scale = min(1.0, 900 / max(h, w))
    small = cv2.resize(rgb, (int(w * scale), int(h * scale))) if scale < 1 else rgb
    sh, sw = small.shape[:2]
    mask = np.zeros((sh, sw), np.uint8)
    m = max(2, int(min(sh, sw) * 0.03))
    rect = (m, m, sw - 2 * m, sh - 2 * m)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    bgr = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)
    cv2.grabCut(bgr, mask, rect, bgd, fgd, max(3, strength), cv2.GC_INIT_WITH_RECT)
    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(fg)
    if n > 1:
        biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        fg = np.where(lab == biggest, 255, 0).astype(np.uint8)
    fg = cv2.resize(fg, (w, h), interpolation=cv2.INTER_LINEAR) if scale < 1 else fg
    fg = cv2.GaussianBlur(fg, (5, 5), 0)
    rgba = np.dstack([rgb, fg])
    return Image.fromarray(rgba, "RGBA")


def run_bg_remove(ctx: RunContext) -> list[str]:
    from PIL import Image
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        ctx.log(f"Убираю фон: {Path(f).name}…")
        out = remove_background(open_image(f), int(ctx.p("strength", 5)))
        bgc = ctx.p("background", "Прозрачный")
        if bgc != "Прозрачный":
            col = {"Белый": (255, 255, 255), "Чёрный": (0, 0, 0), "Синий (на документы)": (70, 130, 220)}[bgc]
            base = Image.new("RGB", out.size, col)
            base.paste(out, mask=out.split()[-1])
            out = base
        dst = ctx.out_path(f, " (без фона)", ".png")
        out.save(dst)
        outs.append(str(dst))
    ctx.log("Готово. Лучше всего выходит, когда предмет или человек в центре и фон отличается по цвету.")
    return outs


register_tool(Tool("img_convert", "images", "Картинки: другой формат",
                   "JPG, PNG, WEBP, HEIC с iPhone, BMP, TIFF → JPG, PNG, WEBP, ICO (значок) или PDF. Пачкой.",
                   run_img_convert, inputs=IMG_IN,
                   params=[Param("format", "В какой формат", "choice", "JPG", IMG_FORMATS),
                           Param("quality", "Качество JPG/WEBP", "int", 90)],
                   emoji="🖼", keywords="heic jpg png webp ico формат картинки фото"))
register_tool(Tool("img_compress", "images", "Сжать картинки",
                   "Уменьшает вес фото для почты, сайта и мессенджеров почти без видимой потери качества.",
                   run_img_compress, inputs=IMG_IN,
                   params=[Param("quality", "Качество (1–100)", "int", 75),
                           Param("max_side", "Макс. сторона, px (0 — не менять)", "int", 2000),
                           Param("format", "Формат", "choice", "Как было", ["Как было", "JPG", "WEBP", "PNG"])],
                   emoji="🗜", keywords="сжать фото уменьшить вес картинки"))
register_tool(Tool("img_resize", "images", "Изменить размер",
                   "Меняет размер картинок в процентах или в пикселях, с сохранением пропорций.",
                   run_img_resize, inputs=IMG_IN,
                   params=[Param("mode", "Как", "choice", "Процент", ["Процент", "Пиксели"]),
                           Param("percent", "Процент", "int", 50),
                           Param("width", "Ширина, px", "int", 1920), Param("height", "Высота, px", "int", 0),
                           Param("keep", "Сохранять пропорции", "bool", True)],
                   emoji="↔", keywords="размер разрешение уменьшить увеличить пиксели"))
register_tool(Tool("img_crop", "images", "Обрезать картинки",
                   "Обрезает пустые края или делает нужные пропорции: квадрат, 16:9 для YouTube, 9:16 для Shorts.",
                   run_img_crop, inputs=IMG_IN,
                   params=[Param("mode", "Как обрезать", "choice", "Обрезать пустые края",
                                 ["Обрезать пустые края"] + list(RATIOS)),
                           Param("pad", "Отступ от края, px", "int", 10)],
                   emoji="✂", keywords="обрезать кадрировать квадрат 16:9"))
register_tool(Tool("img_rotate", "images", "Повернуть или отразить",
                   "Поворачивает и отражает картинки пачкой.",
                   run_img_rotate, inputs=IMG_IN,
                   params=[Param("action", "Что сделать", "choice", "Повернуть на 90° вправо",
                                 ["Повернуть на 90° вправо", "Повернуть на 90° влево", "Повернуть на 180°",
                                  "Отразить по горизонтали", "Отразить по вертикали"])],
                   emoji="🔃", keywords="повернуть отразить зеркало"))
register_tool(Tool("img_bg_remove", "images", "Удалить фон",
                   "Убирает фон за предметом или человеком без интернета. Фон можно сделать прозрачным, белым или синим.",
                   run_bg_remove, inputs=IMG_IN,
                   params=[Param("background", "Новый фон", "choice", "Прозрачный",
                                 ["Прозрачный", "Белый", "Чёрный", "Синий (на документы)"]),
                           Param("strength", "Точность (3–10)", "int", 5)],
                   emoji="🪄", keywords="удалить фон вырезать прозрачный png"))


# ============================================================== QR и штрихкоды

QR_KINDS = ["Текст или ссылка", "Wi-Fi", "Контакт (визитка)", "Телефон", "Email"]


def make_qr_image(data: str, box: int = 10, color: str = "#000000"):
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M
    q = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=box, border=2)
    q.add_data(data)
    q.make(fit=True)
    return q.make_image(fill_color=color, back_color="white").convert("RGB")


def qr_payload(kind: str, p: dict) -> str:
    t = str(p.get("text", "")).strip()
    if kind == "Wi-Fi":
        return f"WIFI:T:WPA;S:{p.get('ssid', '')};P:{p.get('wifi_pass', '')};;"
    if kind == "Контакт (визитка)":
        lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{p.get('name', '')}"]
        if p.get("phone"):
            lines.append(f"TEL:{p['phone']}")
        if p.get("email"):
            lines.append(f"EMAIL:{p['email']}")
        if t:
            lines.append(f"NOTE:{t}")
        lines.append("END:VCARD")
        return "\n".join(lines)
    if kind == "Телефон":
        return f"tel:{p.get('phone') or t}"
    if kind == "Email":
        return f"mailto:{p.get('email') or t}"
    return t


def run_qr_make(ctx: RunContext) -> list[str]:
    kind = ctx.p("kind", "Текст или ссылка")
    data = qr_payload(kind, ctx.params)
    if not data.strip() or data in ("tel:", "mailto:"):
        raise UserError("Заполни, что зашить в код (текст, ссылку, Wi-Fi или контакт).")
    outs = []
    if ctx.p("code", "QR-код") == "QR-код":
        im = make_qr_image(data, max(4, int(ctx.p("size", 10))), ctx.p("color", "#000000") or "#000000")
    else:
        im = make_barcode(ctx.p("text", ""), ctx.p("code"))
    name = ctx.p("name", "").strip() or ("QR-код" if ctx.p("code", "QR-код") == "QR-код" else "Штрихкод")
    dst = ctx.out_path(None, "", ".png", stem=name)
    im.save(dst)
    outs.append(str(dst))
    for f in ctx.files:
        if Path(f).suffix.lower() == ".pdf":
            outs.append(_stamp_image_pdf(ctx, f, im, " (с QR)", ctx.p("pages", "1"), "Правый нижний угол", 90))
    ctx.log(f"Готово: {dst.name}")
    return outs


BAR_KINDS = ["QR-код", "Штрихкод EAN-13", "Штрихкод Code128"]


def make_barcode(text: str, kind: str):
    import barcode
    from barcode.writer import ImageWriter
    text = str(text).strip()
    if not text:
        raise UserError("Впиши цифры или текст для штрихкода.")
    if kind == "Штрихкод EAN-13":
        digits = "".join(ch for ch in text if ch.isdigit())
        if len(digits) not in (12, 13):
            raise UserError("Для EAN-13 нужно 12 или 13 цифр.")
        cls = barcode.get_barcode_class("ean13")
        code = cls(digits[:12], writer=ImageWriter())
    else:
        cls = barcode.get_barcode_class("code128")
        code = cls(text, writer=ImageWriter())
    buf = io.BytesIO()
    code.write(buf, options={"module_height": 15, "font_size": 10, "quiet_zone": 3})
    from PIL import Image
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


register_tool(Tool("qr_make", "qr", "Создать QR-код или штрихкод",
                   "QR со ссылкой, текстом, Wi-Fi или визиткой, штрихкоды EAN-13 и Code128. Можно сразу поставить в PDF.",
                   run_qr_make, inputs=".pdf", needs_files=False,
                   params=[Param("code", "Какой код", "choice", "QR-код", BAR_KINDS),
                           Param("kind", "Что зашить (для QR)", "choice", "Текст или ссылка", QR_KINDS),
                           Param("text", "Текст, ссылка или цифры", "text", ""),
                           Param("ssid", "Wi-Fi: имя сети", "text", ""),
                           Param("wifi_pass", "Wi-Fi: пароль", "text", ""),
                           Param("name", "Имя (контакт) / имя файла", "text", ""),
                           Param("phone", "Телефон", "text", ""), Param("email", "Email", "text", ""),
                           Param("size", "Размер клетки QR", "int", 10),
                           Param("color", "Цвет QR (#RRGGBB)", "text", "#000000"),
                           Param("pages", "Страницы PDF для вставки", "pages", "1")],
                   emoji="▦", keywords="qr код штрихкод barcode ean wifi визитка"))


def read_codes_from_image(arr) -> list[str]:
    """Читает QR-коды и штрихкоды (EAN, Code128, DataMatrix и др.). arr — картинка numpy в BGR или серая."""
    found: list[str] = []
    try:
        import zxingcpp  # быстрый и точный читатель всех популярных кодов
        import cv2
        rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB) if arr.ndim == 3 else arr
        found += [r.text for r in zxingcpp.read_barcodes(rgb) if r.text]
    except Exception:
        pass
    if not found:
        try:
            import cv2
            ok, decoded, _pts, _ = cv2.QRCodeDetector().detectAndDecodeMulti(arr)
            if ok:
                found += [d for d in decoded if d]
        except Exception:
            pass
    return list(dict.fromkeys(found))


def run_qr_read(ctx: RunContext) -> list[str]:
    import cv2
    import numpy as np
    lines = []
    for f in ctx.files:
        for pi, pix in _pixmaps(f, 200):
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            arr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR if pix.n == 4 else cv2.COLOR_RGB2BGR) if pix.n >= 3 else arr
            codes = read_codes_from_image(arr)
            for c in codes:
                where = f"{Path(f).name}" + (f", стр. {pi + 1}" if f.lower().endswith(".pdf") else "")
                lines.append(f"{where}: {c}")
                ctx.log(f"■ {where}: {c}")
    if not lines:
        ctx.log("Кодов не нашлось. Сделай фото ровнее и крупнее.")
        return []
    dst = ctx.out_path(ctx.files[0], " (коды)", ".txt")
    dst.write_text("\n".join(lines), "utf-8")
    return [str(dst)]


register_tool(Tool("qr_read", "qr", "Прочитать QR и штрихкоды",
                   "Находит и читает QR-коды и штрихкоды на фото, сканах и в PDF.",
                   run_qr_read, inputs=SCAN_IN, emoji="📷", keywords="прочитать распознать qr штрихкод сканировать"))


def run_labels(ctx: RunContext) -> list[str]:
    import pymupdf
    from .editors.sheet_editor import fmt_value, load_book
    from .core import find_font_file
    f = ctx.files[0]
    book = load_book(f)
    sh = book.sheets[0]
    rows, cols = sh.used()
    heads = [fmt_value(book.value(sh.name, 0, c), None) for c in range(cols)]
    code_col = ctx.p("code_col", "").strip() or heads[0]
    if code_col not in heads:
        raise UserError(f"Нет столбца «{code_col}». Есть: {', '.join(heads)}")
    ci = heads.index(code_col)
    ncol, nrow = int(ctx.p("cols", 3)), int(ctx.p("rows", 8))
    pw, ph = pymupdf.paper_size("a4")
    margin = 20
    cw, chh = (pw - 2 * margin) / ncol, (ph - 2 * margin) / nrow
    doc = pymupdf.open()
    font = find_font_file()
    page = None
    k = 0
    kind = ctx.p("code", "QR-код")
    for r in range(1, rows):
        val = fmt_value(book.value(sh.name, r, ci), None)
        if not val:
            continue
        if k % (ncol * nrow) == 0:
            page = doc.new_page(width=pw, height=ph)
        pos = k % (ncol * nrow)
        x0, y0 = margin + (pos % ncol) * cw, margin + (pos // ncol) * chh
        img = make_qr_image(val, 8) if kind == "QR-код" else make_barcode(val, kind)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        side = min(chh - 30, cw * 0.45) if kind == "QR-код" else None
        if kind == "QR-код":
            rect = pymupdf.Rect(x0 + 6, y0 + 6, x0 + 6 + side, y0 + 6 + side)
            trect = pymupdf.Rect(rect.x1 + 6, y0 + 8, x0 + cw - 6, y0 + chh - 6)
        else:
            rect = pymupdf.Rect(x0 + 6, y0 + 6, x0 + cw - 6, y0 + chh * 0.62)
            trect = pymupdf.Rect(x0 + 6, rect.y1 + 2, x0 + cw - 6, y0 + chh - 4)
        page.insert_image(rect, stream=buf.getvalue(), keep_proportion=True)
        text = "\n".join(fmt_value(book.value(sh.name, r, c), None) for c in range(cols) if c != ci
                         and fmt_value(book.value(sh.name, r, c), None))
        if text:
            kw = {"fontfile": font, "fontname": "F0"} if font else {}
            page.insert_textbox(trect, text, fontsize=8, **kw)
        page.draw_rect(pymupdf.Rect(x0, y0, x0 + cw, y0 + chh), color=(0.85, 0.85, 0.85), width=0.4, dashes="[2] 0")
        k += 1
    dst = ctx.out_path(f, " (этикетки)", ".pdf")
    doc.save(dst)
    ctx.log(f"Готово: {k} этикеток на {doc.page_count} листах A4")
    return [str(dst)]


register_tool(Tool("labels", "qr", "Этикетки из таблицы",
                   "Лист этикеток A4 с QR-кодами или штрихкодами по строкам таблицы Excel, с подписями.",
                   run_labels, inputs=".xlsx .xlsm .csv", multi=False,
                   params=[Param("code", "Код", "choice", "QR-код", BAR_KINDS),
                           Param("code_col", "Столбец для кода", "text", "", help="пусто = первый"),
                           Param("cols", "Этикеток в ряд", "int", 3), Param("rows", "Рядов на листе", "int", 8)],
                   emoji="🏷", keywords="этикетки наклейки ценники штрихкоды"))


# ============================================================== подпись, печать, дата на каждой странице

def sign_dir() -> Path:
    d = app_data_dir() / "signatures"
    d.mkdir(parents=True, exist_ok=True)
    return d


def make_stamp(text_round: str, text_center: str, color=(25, 60, 160), size: int = 600):
    """Круглая печать: текст по кругу и в центре."""
    import math
    from PIL import Image, ImageDraw, ImageFont
    from .core import find_font_file
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size / 2
    col = color + (235,)
    d.ellipse([8, 8, size - 8, size - 8], outline=col, width=10)
    d.ellipse([60, 60, size - 60, size - 60], outline=col, width=5)
    font_path = find_font_file()
    fnt = ImageFont.truetype(font_path, int(size * 0.075)) if font_path else ImageFont.load_default()
    text = (text_round.strip().upper() + " • ") if text_round.strip() else ""
    if text:
        n = len(text)
        r = size / 2 - 34
        # длинный текст по кругу — мельче шрифт, чтобы буквы не слипались
        fs_ring = int(min(size * 0.075, 2 * math.pi * r / n * 1.05))
        if font_path:
            fnt = ImageFont.truetype(font_path, max(10, fs_ring))
        for i, ch in enumerate(text):
            ang = -math.pi / 2 + 2 * math.pi * i / n
            ci = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
            ImageDraw.Draw(ci).text((40, 40), ch, font=fnt, fill=col, anchor="mm")
            ci = ci.rotate(-math.degrees(ang) - 90, resample=Image.BICUBIC)
            im.alpha_composite(ci, (int(c + r * math.cos(ang) - 40), int(c + r * math.sin(ang) - 40)))
    if text_center.strip():
        # центр: переносим по словам и подбираем размер, чтобы текст не налезал на внутреннее кольцо
        inner = size - 120
        words = text_center.strip().split()
        best = None
        for fs in range(int(size * 0.09), int(size * 0.035), -2):
            fc = ImageFont.truetype(font_path, fs) if font_path else fnt
            for nlines in (1, 2, 3):
                per = max(1, -(-len(words) // nlines))
                lines = [" ".join(words[k:k + per]) for k in range(0, len(words), per)]
                lh = fs * 1.2
                ok = True
                for i, line in enumerate(lines):
                    w = d.textlength(line, font=fc)
                    y = (i - (len(lines) - 1) / 2) * lh
                    half = math.sqrt(max(0.0, (inner / 2 - 14) ** 2 - (abs(y) + lh / 2) ** 2))
                    if w > 2 * half:
                        ok = False
                        break
                if ok:
                    best = (fc, lines, lh)
                    break
            if best:
                break
        if not best:
            fc = ImageFont.truetype(font_path, int(size * 0.035)) if font_path else fnt
            best = (fc, [text_center.strip()], size * 0.045)
        fc, lines, lh = best
        for i, line in enumerate(lines):
            y = c + (i - (len(lines) - 1) / 2) * lh
            d.text((c, y), line, font=fc, fill=col, anchor="mm")
    return im


def _stamp_image_pdf(ctx: RunContext, f: str, im, suffix: str, pages: str, where: str, size_pt: float,
                     opacity: float = 1.0) -> str:
    import pymupdf
    buf = io.BytesIO()
    im.save(buf, "PNG")
    data = buf.getvalue()
    with pymupdf.open(f) as d:
        for pi in parse_pages(pages, d.page_count):
            page = d[pi]
            r = page.rect
            w = size_pt
            h = size_pt * im.height / im.width
            m = 28
            pos = {"Правый нижний угол": (r.x1 - w - m, r.y1 - h - m), "Левый нижний угол": (r.x0 + m, r.y1 - h - m),
                   "Правый верхний угол": (r.x1 - w - m, r.y0 + m), "Левый верхний угол": (r.x0 + m, r.y0 + m),
                   "Внизу по центру": ((r.width - w) / 2, r.y1 - h - m)}.get(where, (r.x1 - w - m, r.y1 - h - m))
            page.insert_image(pymupdf.Rect(pos[0], pos[1], pos[0] + w, pos[1] + h), stream=data, overlay=True)
        dst = ctx.out_path(f, suffix, ".pdf")
        d.save(dst, garbage=3, deflate=True)
    return str(dst)


WHERE = ["Правый нижний угол", "Левый нижний угол", "Внизу по центру", "Правый верхний угол", "Левый верхний угол"]


def run_stamp_pages(ctx: RunContext) -> list[str]:
    import datetime as dt
    from PIL import Image, ImageDraw, ImageFont
    from .core import find_font_file
    what = ctx.p("what", "Дата и инициалы")
    outs = []
    if what == "Моя подпись":
        sig = sign_dir() / "подпись.png"
        if not sig.exists():
            raise UserError("Подпись ещё не создана. Открой «Редактор PDF» → «Подпись» и нарисуй её один раз.")
        im = Image.open(sig)
        size = 130
    elif what == "Печать":
        im = make_stamp(ctx.p("stamp_round", "") or "ОРГАНИЗАЦИЯ", ctx.p("stamp_center", "") or "ПЕЧАТЬ")
        size = 110
    else:
        text = f"{ctx.p('initials', '').strip()}  {dt.date.today().strftime('%d.%m.%Y')}".strip()
        fp = find_font_file()
        fnt = ImageFont.truetype(fp, 40) if fp else ImageFont.load_default()
        tmp = Image.new("RGBA", (10, 10))
        bb = ImageDraw.Draw(tmp).textbbox((0, 0), text, font=fnt)
        im = Image.new("RGBA", (bb[2] + 20, bb[3] + 16), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 6), text, font=fnt, fill=(20, 30, 90, 255))
        size = im.width * 0.3
    for f in ctx.files:
        outs.append(_stamp_image_pdf(ctx, f, im, " (подписано)", ctx.p("pages", ""), ctx.p("where", WHERE[0]), size))
    ctx.log(f"Готово: {len(outs)}")
    return outs


register_tool(Tool("stamp_pages", "sign", "Подпись, печать или дата на страницах",
                   "Ставит твою подпись, круглую печать или дату с инициалами на все или выбранные страницы PDF.",
                   run_stamp_pages, inputs=".pdf",
                   params=[Param("what", "Что поставить", "choice", "Дата и инициалы", ["Дата и инициалы", "Моя подпись", "Печать"]),
                           Param("initials", "Инициалы", "text", ""),
                           Param("stamp_round", "Печать: текст по кругу", "text", ""),
                           Param("stamp_center", "Печать: текст в центре", "text", ""),
                           Param("where", "Где", "choice", WHERE[0], WHERE),
                           Param("pages", "Страницы", "pages", "")],
                   emoji="✍", keywords="подпись печать штамп дата инициалы каждая страница"))


def run_sign_word(ctx: RunContext) -> list[str]:
    from docx import Document
    from docx.shared import Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from PIL import Image
    what = ctx.p("what", "Моя подпись")
    tmp = sign_dir() / "_tmp.png"
    if what == "Моя подпись" and ctx.p("stamp_round", "") and not (sign_dir() / "подпись.png").exists():
        what = "Печать"       # подписи ещё нет, а текст печати написан — значит, нужна печать
    if what == "Моя подпись":
        src = sign_dir() / "подпись.png"
        if not src.exists():
            raise UserError("Подпись ещё не создана. Открой «Редактор PDF» → «Подпись» и нарисуй её один раз.")
        Image.open(src).save(tmp)
        width = 4.5
    else:
        make_stamp(ctx.p("stamp_round", "") or "ОРГАНИЗАЦИЯ", ctx.p("stamp_center", "") or "ПЕЧАТЬ").save(tmp)
        width = 4.0
    outs = []
    for f in ctx.files:
        d = Document(f)
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p.add_run().add_picture(str(tmp), width=Cm(width))
        dst = ctx.out_path(f, " (подписано)", ".docx")
        d.save(dst)
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}. Подпись добавлена в конец документа, её можно передвинуть в Word.")
    return outs


register_tool(Tool("sign_word", "sign", "Подпись или печать в Word",
                   "Добавляет твою подпись или круглую печать в конец документа Word.",
                   run_sign_word, inputs=".docx",
                   params=[Param("what", "Что", "choice", "Моя подпись", ["Моя подпись", "Печать"]),
                           Param("stamp_round", "Печать: текст по кругу", "text", ""),
                           Param("stamp_center", "Печать: текст в центре", "text", "")],
                   emoji="🖋", keywords="подпись печать ворд docx"))


def _pdf_editor(files, main):
    from .editors.pdf_editor import PdfEditor
    return PdfEditor(files, main)


register_tool(Tool("pdf_editor", "pdfedit", "Редактор PDF",
                   "Правка прямо в PDF: текст, выделение маркером, заметки, рисование, картинки, подпись и печать, "
                   "скрытие личных данных (зачернение), замена текста.",
                   lambda ctx: [], inputs=".pdf", needs_files=False, window="custom", factory=_pdf_editor,
                   emoji="🖊", keywords="редактор пдф править текст подпись выделить зачернить комментарий"))
