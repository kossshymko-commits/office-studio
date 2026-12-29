"""Печать с выбором принтера и отправка результата: почта, Telegram, WhatsApp, ВКонтакте, Одноклассники."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QMimeData, QRectF, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QWidget

from .core import APP_NAME

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif"}
TEXT_EXT = {".txt", ".md", ".csv", ".log", ".html", ".htm"}
OFFICE_EXT = {".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp"}


# ============================================================== печать

def printable(files: list[str]) -> list[str]:
    return [f for f in files if Path(f).suffix.lower() in IMG_EXT | TEXT_EXT | OFFICE_EXT | {".pdf"}]


def _as_pdf(path: str) -> str:
    """Офисные файлы сначала превращаем в PDF (через MS Office или LibreOffice), чтобы печать была точной."""
    from .office_engine import to_pdf
    dst = Path(tempfile.mkdtemp(prefix="officestudio_print_")) / (Path(path).stem + ".pdf")
    return str(to_pdf(path, dst, log=lambda m: None))


def print_files(parent: QWidget, files: list[str], printer=None, duplex: str = "", copies: int = 1) -> bool:
    """Окно выбора принтера (сам принтер, копии, страницы, двусторонняя), затем печать всех файлов.
    printer — уже настроенный принтер (для самопроверки), тогда окно не показывается."""
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    files = printable(files)
    if not files:
        QMessageBox.information(parent, APP_NAME, "Нечего печатать: эти файлы не документы и не картинки.")
        return False
    pr = printer or QPrinter(QPrinter.HighResolution)
    pr.setDocName(Path(files[0]).name)
    if duplex == "long":
        pr.setDuplex(QPrinter.DuplexLongSide)
    elif duplex == "short":
        pr.setDuplex(QPrinter.DuplexShortSide)
    if copies > 1:
        pr.setCopyCount(copies)
    if printer is None:
        dlg = QPrintDialog(pr, parent)
        dlg.setWindowTitle("Печать — выбери принтер")
        dlg.setOption(QPrintDialog.PrintToFile, True)
        dlg.setOption(QPrintDialog.PrintPageRange, True)
        if dlg.exec() != QPrintDialog.Accepted:
            return False
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        painter = QPainter()
        if not painter.begin(pr):
            raise RuntimeError("Принтер не отвечает. Проверь, что он включён и подключён.")
        first = True
        a, b = pr.fromPage(), pr.toPage()      # 0 — все страницы
        for f in files:
            ext = Path(f).suffix.lower()
            if ext in OFFICE_EXT:
                f, ext = _as_pdf(f), ".pdf"
            if ext == ".pdf":
                import pymupdf
                with pymupdf.open(f) as d:
                    for i in range(d.page_count):
                        if a and not (a - 1 <= i <= b - 1):
                            continue
                        if not first:
                            pr.newPage()
                        first = False
                        dpi = min(300, max(150, pr.resolution()))
                        pix = d[i].get_pixmap(dpi=dpi)
                        _draw_fit(painter, pr, QImage.fromData(pix.tobytes("png")))
            elif ext in IMG_EXT:
                from .tools_scan import open_image
                import io
                im = open_image(f).convert("RGB")
                buf = io.BytesIO()
                im.save(buf, "PNG")
                if not first:
                    pr.newPage()
                first = False
                _draw_fit(painter, pr, QImage.fromData(buf.getvalue()))
            else:
                from .textio import read_text_file
                first = _print_text(painter, pr, read_text_file(f), ext in (".html", ".htm"), first)
        if painter.isActive():
            painter.end()
        return True
    except Exception as e:
        QMessageBox.warning(parent, APP_NAME, f"Не получилось напечатать: {e}")
        return False
    finally:
        QApplication.restoreOverrideCursor()


def _page_rect(pr) -> QRectF:
    from PySide6.QtGui import QPageLayout
    r = pr.pageLayout().paintRectPixels(pr.resolution())
    return QRectF(0, 0, r.width(), r.height())


def _print_text(p: QPainter, pr, text: str, is_html: bool, first: bool) -> bool:
    """Текст печатается тем же заданием, что и остальные файлы: постранично, шрифт 11 pt."""
    from PySide6.QtCore import QSizeF
    from PySide6.QtGui import QFont, QTextDocument
    page = _page_rect(pr)
    doc = QTextDocument()
    font = QFont("Segoe UI")
    font.setPointSizeF(11 * pr.resolution() / 72)   # пункты в точки принтера
    doc.setDefaultFont(font)
    doc.setHtml(text) if is_html else doc.setPlainText(text)
    doc.setPageSize(QSizeF(page.width(), page.height()))
    pages = max(1, doc.pageCount())
    for i in range(pages):
        if not first:
            pr.newPage()
        first = False
        p.save()
        p.translate(0, -i * page.height())
        doc.drawContents(p, QRectF(0, i * page.height(), page.width(), page.height()))
        p.restore()
    return first


def _draw_fit(p: QPainter, pr, img: QImage):
    target = _page_rect(pr)
    s = min(target.width() / img.width(), target.height() / img.height())
    w, h = img.width() * s, img.height() * s
    p.drawImage(QRectF((target.width() - w) / 2, (target.height() - h) / 2, w, h), img)


# ============================================================== отправка

def copy_files(files: list[str]) -> None:
    """Кладёт файлы в буфер обмена как из проводника: дальше Ctrl+V в любом мессенджере или письме."""
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(str(Path(f).resolve())) for f in files])
    QApplication.clipboard().setMimeData(md)


def show_in_folder(path: str) -> None:
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(Path(path))])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))


def _outlook_mail(files: list[str]) -> bool:
    """Outlook: новое письмо с вложениями (если Outlook установлен)."""
    if sys.platform != "win32":
        return False
    try:
        import win32com.client  # type: ignore
        ol = win32com.client.Dispatch("Outlook.Application")
        m = ol.CreateItem(0)
        m.Subject = ", ".join(Path(f).name for f in files)[:180]
        m.Body = "Файлы во вложении.\n"
        for f in files:
            m.Attachments.Add(str(Path(f).resolve()))
        m.Display(False)
        return True
    except Exception:
        return False


def _mapi_mail(files: list[str]) -> bool:
    """Почтовая программа по умолчанию (Outlook, Thunderbird, «Почта» и др.) через стандарт Windows MAPI."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class MapiFileDesc(ctypes.Structure):
            _fields_ = [("ulReserved", wintypes.ULONG), ("flFlags", wintypes.ULONG), ("nPosition", wintypes.ULONG),
                        ("lpszPathName", ctypes.c_char_p), ("lpszFileName", ctypes.c_char_p),
                        ("lpFileType", ctypes.c_void_p)]

        class MapiMessage(ctypes.Structure):
            _fields_ = [("ulReserved", wintypes.ULONG), ("lpszSubject", ctypes.c_char_p),
                        ("lpszNoteText", ctypes.c_char_p), ("lpszMessageType", ctypes.c_char_p),
                        ("lpszDateReceived", ctypes.c_char_p), ("lpszConversationID", ctypes.c_char_p),
                        ("flFlags", wintypes.ULONG), ("lpOriginator", ctypes.c_void_p),
                        ("nRecipCount", wintypes.ULONG), ("lpRecips", ctypes.c_void_p),
                        ("nFileCount", wintypes.ULONG), ("lpFiles", ctypes.POINTER(MapiFileDesc))]

        enc = "mbcs"
        arr = (MapiFileDesc * len(files))()
        keep = []
        for i, f in enumerate(files):
            pth = str(Path(f).resolve()).encode(enc, "replace")
            nm = Path(f).name.encode(enc, "replace")
            keep += [pth, nm]
            arr[i] = MapiFileDesc(0, 0, 0xFFFFFFFF, pth, nm, None)
        subj = ", ".join(Path(f).name for f in files)[:180].encode(enc, "replace")
        msg = MapiMessage(0, subj, "Файлы во вложении.".encode(enc, "replace"), None, None, None, 0, None, 0, None,
                          len(files), arr)
        mapi = ctypes.WinDLL("mapi32.dll")
        MAPI_LOGON_UI, MAPI_DIALOG = 0x1, 0x8
        # MAPISendMail открывает окно письма; ждать его в отдельном потоке, чтобы программа не зависала
        import threading
        res = {"rc": None}

        def go():
            res["rc"] = mapi.MAPISendMail(0, 0, ctypes.byref(msg), MAPI_LOGON_UI | MAPI_DIALOG, 0)
        th = threading.Thread(target=go, daemon=True)
        th.start()
        th.join(1.5)
        return res["rc"] in (None, 0)   # None — окно письма ещё открыто, значит всё хорошо
    except Exception:
        return False


def _telegram_exe() -> Path | None:
    for base in (os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", "")):
        for sub in ("Telegram Desktop\\Telegram.exe", "Programs\\Telegram Desktop\\Telegram.exe"):
            p = Path(base) / sub
            if base and p.exists():
                return p
    return None


SITES = {
    "telegram": ("Telegram", "https://web.telegram.org/"),
    "whatsapp": ("WhatsApp", "https://web.whatsapp.com/"),
    "vk": ("ВКонтакте", "https://vk.com/im"),
    "ok": ("Одноклассники", "https://ok.ru/messages"),
    "mail": ("почту в браузере", "https://mail.google.com/mail/?view=cm"),
}


def send(parent: QWidget, files: list[str], where: str, toast=None) -> None:
    files = [f for f in files if Path(f).exists()]
    if not files:
        return
    say = toast or (lambda t: QMessageBox.information(parent, APP_NAME, t))
    if where == "email":
        if _outlook_mail(files) or _mapi_mail(files):
            say("✉ Открыл новое письмо с файлами — впиши адрес и отправь.")
            return
        copy_files(files)
        QDesktopServices.openUrl(QUrl(SITES["mail"][1]))
        say("✉ Почтовой программы нет, открыл почту в браузере. Файлы скопированы — нажми Ctrl+V в письме "
            "или перетащи их из открывшейся папки.")
        show_in_folder(files[0])
        return
    if where == "telegram":
        exe = _telegram_exe()
        if exe is not None:
            for f in files:
                subprocess.Popen([str(exe), "-sendpath", str(Path(f).resolve())])
            say("✈ Telegram открыт: выбери чат, куда отправить файл.")
            return
    if where in SITES:
        copy_files(files)
        name, url = SITES[where]
        QDesktopServices.openUrl(QUrl(url))
        show_in_folder(files[0])
        say(f"📋 Файлы скопированы. Открыл {name} и папку с файлом: выбери чат и нажми Ctrl+V "
            f"или перетащи файл в окно чата.")
        return
    if where == "copy":
        copy_files(files)
        say("📋 Файлы скопированы: вставь Ctrl+V в любое письмо, чат или папку.")
    elif where == "folder":
        show_in_folder(files[0])


def send_menu(parent: QWidget, files_fn, toast=None) -> QMenu:
    """Меню «Отправить» для кнопки: files_fn возвращает текущие файлы-результаты."""
    m = QMenu(parent)
    for key, text in (("email", "✉  По почте"), ("telegram", "✈  В Telegram"), ("whatsapp", "🟢  В WhatsApp"),
                      ("vk", "🔵  ВКонтакте"), ("ok", "🟠  Одноклассники"), (None, None),
                      ("copy", "📋  Скопировать файл (Ctrl+V куда угодно)"), ("folder", "📂  Показать в папке")):
        if key is None:
            m.addSeparator()
            continue
        a = m.addAction(text)
        a.triggered.connect(lambda _=False, k=key: send(parent, files_fn(), k, toast))
    return m


def outgoing_path(name: str) -> Path:
    """Временная папка для отправки текущего документа: имя файла остаётся понятным получателю."""
    d = Path(tempfile.mkdtemp(prefix="officestudio_send_"))
    return d / name


def editor_actions(win, toolbar, export_fn, print_fn=None, toast=None):
    """Кнопки «🖨 Печать» и «📤 Отправить» в панели редактора.
    export_fn() сохраняет текущий документ во временный файл (или отдаёт сохранённый) и возвращает путь."""
    from PySide6.QtGui import QAction, QKeySequence
    from PySide6.QtWidgets import QToolButton

    def files():
        try:
            p = export_fn()
        except Exception as e:
            QMessageBox.warning(win, APP_NAME, f"Не получилось подготовить файл: {e}")
            return []
        return [p] if p else []

    if print_fn is not False:
        a = QAction("🖨 Печать", win)
        a.setShortcut(QKeySequence("Ctrl+P"))
        a.setToolTip("Печать с выбором принтера")
        a.triggered.connect(print_fn or (lambda: print_files(win, files())))
        toolbar.addAction(a)
    b = QToolButton(win)
    b.setText("📤 Отправить")
    b.setToolTip("По почте, в Telegram, WhatsApp, ВКонтакте, Одноклассники")
    b.setPopupMode(QToolButton.InstantPopup)
    b.setMenu(send_menu(win, files, toast))
    toolbar.addWidget(b)
    return b


# ============================================================== понимание просьбы «распечатай / отправь»
import re as _re

_INTENTS = [
    ("print", r"распечат|напечат|принтер|на печать|\bprint"),
    ("telegram", r"телеграм|telegram|\bтг\b"),
    ("whatsapp", r"вотсап|ватсап|whatsapp|вацап"),
    ("vk", r"вконтакт|\bвк\b|\bvk\b"),
    ("ok", r"одноклассник|\bок\.ру|\bok\.ru"),
    ("email", r"почт|e-?mail|имейл|емейл|письм|gmail|outlook"),
]
_SEND = r"отправ|пошли|скинь|перешли|поделись|отошли|send"


def intents(text: str) -> list[str]:
    """Какие действия «после» есть в просьбе: печать и/или отправка куда-то."""
    t = (text or "").lower()
    out = []
    for key, rx in _INTENTS:
        if _re.search(rx, t):
            if key != "print" and key != "email" and not _re.search(_SEND + r"|в " + rx, t):
                continue
            out.append(key)
    if "email" in out and len(out) > 1 and not _re.search(r"почт|e-?mail|имейл|емейл|gmail|outlook", t):
        out.remove("email")          # «письмо в ВК» — это сообщение, а не почта
    if not out and _re.search(_SEND, t) and not _re.search(r"на печать", t):
        out.append("menu")
    return out


def strip_intents(text: str) -> str:
    """Просьба без слов про печать/отправку: если пусто — нужно только напечатать/отправить сами файлы."""
    t = (text or "").lower()
    t = _re.sub(r"(и\s+)?(потом\s+|затем\s+|сразу\s+)?(" + _SEND + r")\w*", " ", t)
    for _, rx in _INTENTS:
        t = _re.sub(r"(на|в|по|через)?\s*\w*(" + rx + r")\w*", " ", t)
    t = _re.sub(r"\d*\s*(копи|экземпляр|страниц)\w*|двусторон\w*|цветн\w*|ч/?б", " ", t)
    t = _re.sub(r"\b(его|её|ее|их|это|этот|эти|файл\w*|документ\w*|мне|пожалуйста|плиз|и|на|в|по|с|сразу|потом)\b",
                " ", t)
    return _re.sub(r"[\s,.!?]+", " ", t).strip()


def after(parent, files: list[str], acts: list[str], toast=None) -> None:
    """Выполнить «после»: печать и/или отправку готовых файлов."""
    files = [f for f in files if Path(f).is_file()]
    if not files or not acts:
        return
    for a in acts:
        if a == "print":
            print_files(parent, files)
        elif a == "menu":
            from PySide6.QtGui import QCursor
            send_menu(parent, lambda: files, toast).exec(QCursor.pos())
        else:
            send(parent, files, a, toast)
