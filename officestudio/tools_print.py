"""Этап 5: печать и сканер (несколько страниц на листе, буклет, печать пачкой, сканер в PDF) и облака."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, get_setting, register_tool, unique_path

PRINTABLE = ".pdf .docx .doc .odt .rtf .xlsx .xls .ods .csv .pptx .ppt .odp .txt .md .jpg .jpeg .png .bmp .tif .tiff .webp .heic"


def to_pdf_any(path: str, tmpdir: Path) -> str:
    """Любой печатаемый файл → PDF (для раскладки по листам)."""
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return path
    dst = tmpdir / (Path(path).stem + ".pdf")
    if ext in (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".heic"):
        import pymupdf
        from .tools_scan import open_image
        import io
        im = open_image(path).convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)
        d = pymupdf.open()
        w, h = im.size
        a4 = pymupdf.paper_rect("a4")
        pg = d.new_page(width=a4.width if w <= h else a4.height, height=a4.height if w <= h else a4.width)
        pg.insert_image(pg.rect + (20, 20, -20, -20), stream=buf.getvalue(), keep_proportion=True)
        d.save(dst)
        return str(dst)
    if ext in (".txt", ".md", ".csv"):
        import pymupdf
        from .textio import read_text_file
        from .core import find_font_file
        d = pymupdf.open()
        font = find_font_file()
        text = read_text_file(path)
        rect = pymupdf.paper_rect("a4")
        lines = text.splitlines() or [""]
        per = 60
        for k in range(0, len(lines), per):
            pg = d.new_page(width=rect.width, height=rect.height)
            box = rect + (50, 50, -50, -50)
            if font:
                pg.insert_font(fontname="F", fontfile=font)
            pg.insert_textbox(box, "\n".join(lines[k:k + per]), fontsize=10, fontname="F" if font else "helv")
        d.save(dst)
        return str(dst)
    from .office_engine import to_pdf
    return str(to_pdf(path, dst, log=lambda m: None))


def nup(src: str, dst: Path, per: int, landscape: bool | None = None, borders: bool = True) -> int:
    import pymupdf
    with pymupdf.open(src) as s:
        a4 = pymupdf.paper_rect("a4")
        cols, rows = {2: (2, 1), 4: (2, 2), 6: (2, 3), 8: (2, 4), 9: (3, 3), 16: (4, 4)}[per]
        if landscape is None:
            landscape = per == 2
        W, H = (a4.height, a4.width) if landscape else (a4.width, a4.height)
        if per in (6, 8) and landscape:
            cols, rows = rows, cols
        out = pymupdf.open()
        m = 18
        cw, ch = (W - 2 * m) / cols, (H - 2 * m) / rows
        for i in range(0, s.page_count, per):
            pg = out.new_page(width=W, height=H)
            for k in range(per):
                if i + k >= s.page_count:
                    break
                c, r = k % cols, k // cols
                cell = pymupdf.Rect(m + c * cw + 4, m + r * ch + 4, m + (c + 1) * cw - 4, m + (r + 1) * ch - 4)
                pg.show_pdf_page(cell, s, i + k)
                if borders:
                    pg.draw_rect(cell, color=(0.75, 0.75, 0.75), width=0.5)
        out.save(dst, garbage=3, deflate=True)
        return out.page_count


def booklet(src: str, dst: Path) -> int:
    """Буклет: листы A4 в альбом, по 2 страницы A5 с каждой стороны; сложить пополам и скрепить."""
    import pymupdf
    with pymupdf.open(src) as s:
        n = s.page_count
        total = (n + 3) // 4 * 4
        order = []
        for i in range(total // 4):
            order += [(total - 1 - 2 * i, 2 * i), (2 * i + 1, total - 2 - 2 * i)]
        a4 = pymupdf.paper_rect("a4")
        W, H = a4.height, a4.width
        out = pymupdf.open()
        for left, right in order:
            pg = out.new_page(width=W, height=H)
            for idx, x0 in ((left, 0), (right, W / 2)):
                if idx < n:
                    pg.show_pdf_page(pymupdf.Rect(x0 + 14, 14, x0 + W / 2 - 14, H - 14), s, idx)
        out.save(dst, garbage=3, deflate=True)
        return out.page_count


def run_nup(ctx: RunContext) -> list[str]:
    import tempfile
    per = int(str(ctx.p("per", "2")).split()[0])
    outs = []
    tmp = Path(tempfile.mkdtemp())
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        pdf = to_pdf_any(f, tmp)
        dst = ctx.out_path(f, f" ({per} на листе)", ".pdf")
        n = nup(pdf, dst, per, None, ctx.p("borders", True))
        ctx.log(f"✔ {dst.name}: листов {n}")
        outs.append(str(dst))
    return outs


register_tool(Tool("print_nup", "print", "2 или 4 страницы на листе",
                   "Раскладывает документ по 2, 4, 6, 8, 9 или 16 страниц на лист — экономия бумаги и шпаргалки.",
                   run_nup, inputs=PRINTABLE,
                   params=[Param("per", "Страниц на листе", "choice", "2", ["2", "4", "6", "8", "9", "16"]),
                           Param("borders", "Тонкие рамки вокруг страниц", "bool", True)],
                   emoji="▦", keywords="2 страницы на листе 4 на листе экономия бумаги несколько страниц печать"))


def run_booklet(ctx: RunContext) -> list[str]:
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    outs = []
    for f in ctx.files:
        pdf = to_pdf_any(f, tmp)
        dst = ctx.out_path(f, " (буклет)", ".pdf")
        n = booklet(pdf, dst)
        ctx.log(f"✔ {dst.name}: сторон {n} (листов бумаги {n // 2})")
        outs.append(str(dst))
    ctx.log("Печатай с двух сторон, переворот по короткому краю. Потом сложи стопку пополам — получится книжка.")
    return outs


register_tool(Tool("print_booklet", "print", "Буклет (книжка)",
                   "Раскладывает страницы так, чтобы после двусторонней печати стопку можно было сложить пополам "
                   "в книжку A5.",
                   run_booklet, inputs=PRINTABLE,
                   emoji="📒", keywords="буклет книжка брошюра сложить пополам печать a5"))


def _print_window(files, main):
    from .win5 import PrintWindow
    return PrintWindow(files, main)


def _scanner_window(files, main):
    from .win5 import ScannerWindow
    return ScannerWindow(files, main)


register_tool(Tool("print_batch", "print", "Печать пачкой",
                   "Печатает много файлов разом: PDF, Word, Excel, фото. Копии, двусторонняя печать, 2 или 4 на листе, "
                   "буклет — и выбор принтера.",
                   lambda ctx: [], inputs=PRINTABLE, needs_files=False, window="custom", factory=_print_window,
                   emoji="🖨", keywords="напечатать много файлов печать пачкой принтер двусторонняя"))
register_tool(Tool("scanner", "print", "Сканер в PDF",
                   "Сканирует страницы со сканера или МФУ и собирает их в один PDF, по желанию сразу с распознанным "
                   "текстом.",
                   lambda ctx: [], needs_files=False, window="custom", factory=_scanner_window,
                   emoji="📠", keywords="сканер сканировать мфу скан в pdf"))


# ============================================================== облака

def cloud_folders() -> dict[str, Path]:
    """Папки облаков, установленных на компьютере: туда достаточно положить файл — он сам загрузится."""
    home = Path.home()
    found: dict[str, Path] = {}
    env = os.environ
    for key, name in (("OneDriveConsumer", "OneDrive"), ("OneDrive", "OneDrive"), ("OneDriveCommercial", "OneDrive (работа)")):
        p = env.get(key)
        if p and Path(p).is_dir():
            found.setdefault(name, Path(p))
    cands = {
        "Яндекс Диск": [home / "YandexDisk", home / "Яндекс.Диск", Path(env.get("USERPROFILE", home)) / "YandexDisk"],
        "Google Диск": [Path("G:/Мой диск"), Path("G:/My Drive"), home / "Google Drive", home / "Google Диск",
                        home / "My Drive"],
        "Dropbox": [home / "Dropbox"],
        "Облако Mail.ru": [home / "Облако Mail.Ru", home / "Cloud Mail.Ru"],
        "iCloud": [home / "iCloudDrive", home / "iCloud Drive"],
    }
    if sys.platform == "win32":
        for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
            for nm in ("Мой диск", "My Drive"):
                cands["Google Диск"].append(Path(f"{letter}:/{nm}"))
    for name, paths in cands.items():
        for p in paths:
            try:
                if p.is_dir():
                    found.setdefault(name, p)
                    break
            except OSError:
                pass
    extra = get_setting("cloud_folder_custom", "")
    if extra and Path(extra).is_dir():
        found["Своя папка облака"] = Path(extra)
    return found


def webdav_upload(files: list[str], login: str, password: str, folder: str, ctx: RunContext) -> list[str]:
    """Яндекс Диск по WebDAV: логин и пароль приложения (не основной пароль от почты)."""
    import base64
    import ssl
    import urllib.parse
    import urllib.request
    base = "https://webdav.yandex.ru"
    auth = "Basic " + base64.b64encode(f"{login}:{password}".encode()).decode()
    ctx_ssl = ssl.create_default_context()
    try:
        import certifi
        ctx_ssl = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass

    def req(method: str, path: str, data=None, headers=None):
        r = urllib.request.Request(base + urllib.parse.quote(path), data=data, method=method,
                                   headers={"Authorization": auth, **(headers or {})})
        return urllib.request.urlopen(r, timeout=120, context=ctx_ssl)

    folder = "/" + folder.strip("/") if folder.strip("/") else ""
    path = ""
    for part in [p for p in folder.split("/") if p]:
        path += "/" + part
        try:
            req("MKCOL", path)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise UserError("Яндекс не пустил: проверь логин и пароль приложения (создаётся на id.yandex.ru → "
                                "Безопасность → Пароли приложений → Файлы WebDAV).")
            if e.code not in (405, 409):
                raise
    out = []
    for i, f in enumerate(files):
        ctx.progress(i, len(files))
        data = Path(f).read_bytes()
        try:
            req("PUT", f"{folder}/{Path(f).name}", data, {"Content-Type": "application/octet-stream"})
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise UserError("Яндекс не пустил: проверь логин и пароль приложения.")
            raise UserError(f"Яндекс Диск ответил ошибкой {e.code} на {Path(f).name}")
        out.append(f"Яндекс Диск:{folder}/{Path(f).name}")
        ctx.log(f"☁ {Path(f).name} → Яндекс Диск{folder or '/'}")
    return out


def run_cloud(ctx: RunContext) -> list[str]:
    where = ctx.p("where", "")
    sub = (ctx.p("folder", "") or "Office Studio").strip()
    files = [f for f in ctx.files if Path(f).is_file()]
    if where.startswith("Яндекс Диск (по паролю приложения)"):
        login, pwd = ctx.p("login", ""), ctx.p("app_password", "")
        if not (login and pwd):
            raise UserError("Впиши логин Яндекса и пароль приложения для Диска.")
        webdav_upload(files, login, pwd, sub, ctx)
        return []
    folders = cloud_folders()
    name = where.split(" — ")[0]
    if name not in folders:
        raise UserError("Не нашёл папку этого облака на компьютере. Установи программу облака (Яндекс Диск, "
                        "Google Диск, OneDrive) или выбери «Яндекс Диск (по паролю приложения)».")
    dst_dir = folders[name] / sub
    dst_dir.mkdir(parents=True, exist_ok=True)
    outs = []
    for i, f in enumerate(files):
        ctx.progress(i, len(files))
        dst = unique_path(dst_dir / Path(f).name)
        shutil.copy2(f, dst)
        outs.append(str(dst))
    ctx.log(f"☁ Скопировано в {name}: {len(outs)}. Программа облака загрузит их сама, когда будет интернет.")
    return outs


def cloud_choices() -> list[str]:
    ch = [f"{k} — {v}" for k, v in cloud_folders().items()]
    return ch + ["Яндекс Диск (по паролю приложения)"]


register_tool(Tool("cloud_save", "cloud", "Сохранить в облако",
                   "Кладёт файлы в Яндекс Диск, Google Диск, OneDrive или Dropbox (если их программа стоит на "
                   "компьютере), или прямо на Яндекс Диск по паролю приложения.",
                   run_cloud,
                   params=[Param("where", "Куда", "choice", "", []),
                           Param("folder", "Папка в облаке", "text", "Office Studio"),
                           Param("login", "Логин Яндекса (только для загрузки по паролю)", "text", ""),
                           Param("app_password", "Пароль приложения Яндекса", "password", "")],
                   emoji="☁", keywords="облако яндекс диск google drive onedrive dropbox загрузить сохранить в облако"))


def refresh_cloud_param() -> None:
    """Список облаков на этом компьютере (вызывается при открытии окна)."""
    from .core import TOOLS
    t = TOOLS.get("cloud_save")
    if t:
        ch = cloud_choices()
        t.params[0].choices = ch
        t.params[0].default = ch[0]


refresh_cloud_param()
