"""Этап 5: окна «Читалка», «Печать пачкой», «Сканер»."""
from __future__ import annotations

import base64
import html as htmlmod
import re
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QSlider, QSpinBox, QSplitter, QTextBrowser, QVBoxLayout, QWidget,
)

from . import share
from .core import APP_NAME, get_setting, set_setting
from .gui import FileList, Worker, info, open_path

THEMES = {"Светлая": ("#ffffff", "#1f2937"), "Бумага": ("#f5ecd7", "#3b2f1e"), "Тёмная": ("#16161d", "#d6d3cd")}


class ReaderWindow(QMainWindow):
    def __init__(self, files=None, main=None):
        super().__init__()
        self.main = main
        self.setWindowTitle(f"📖 Читалка — {APP_NAME}")
        self.resize(1100, 780)
        self.book = None
        self.path = ""
        root = QWidget()
        lay = QVBoxLayout(root)
        bar = QHBoxLayout()
        b = QPushButton("📂 Открыть книгу")
        b.clicked.connect(self.pick)
        bar.addWidget(b)
        self.title = QLabel("")
        self.title.setObjectName("h1")
        bar.addWidget(self.title, 1)
        bar.addWidget(QLabel("Шрифт"))
        self.size = QSlider(Qt.Horizontal)
        self.size.setRange(12, 32)
        self.size.setValue(int(get_setting("reader_size", 18)))
        self.size.setFixedWidth(140)
        self.size.valueChanged.connect(self.restyle)
        bar.addWidget(self.size)
        self.theme = QComboBox()
        self.theme.addItems(list(THEMES))
        self.theme.setCurrentText(get_setting("reader_theme", "Бумага"))
        self.theme.currentTextChanged.connect(self.restyle)
        bar.addWidget(self.theme)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Найти в книге…")
        self.find.returnPressed.connect(lambda: self.view.find(self.find.text()))
        self.find.setFixedWidth(180)
        bar.addWidget(self.find)
        b = QPushButton("🔄 В другой формат")
        b.clicked.connect(self.convert)
        bar.addWidget(b)
        lay.addLayout(bar)
        split = QSplitter(Qt.Horizontal)
        self.toc = QListWidget()
        self.toc.setMaximumWidth(300)
        self.toc.itemClicked.connect(lambda it: self.view.scrollToAnchor(it.data(Qt.UserRole)))
        split.addWidget(self.toc)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        split.addWidget(self.view)
        split.setSizes([260, 840])
        lay.addWidget(split, 1)
        self.status = QLabel("")
        self.status.setObjectName("sub")
        lay.addWidget(self.status)
        self.setCentralWidget(root)
        self.view.verticalScrollBar().valueChanged.connect(self._progress)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._save_pos)
        if files:
            QTimer.singleShot(50, lambda: self.load(files[0]))
        elif get_setting("reader_last", ""):
            last = get_setting("reader_last", "")
            if Path(last).exists():
                QTimer.singleShot(50, lambda: self.load(last))

    def pick(self):
        p, _ = QFileDialog.getOpenFileName(self, "Открыть книгу", "", "Книги (*.epub *.fb2 *.fbz *.mobi *.azw3 *.docx "
                                                                     "*.txt *.md *.html)")
        if p:
            self.load(p)

    def load(self, path: str):
        from .tools_books import read_any
        self.status.setText("Открываю…")
        w = Worker(read_any, path)
        w.done.connect(lambda b: self._show(path, b))
        w.failed.connect(lambda m: (self.status.setText(""), QMessageBox.warning(self, APP_NAME, m.split("\n")[0])))
        self._w = w
        w.start()

    def _show(self, path: str, book):
        self.book, self.path = book, path
        set_setting("reader_last", path)
        self.status.setText(f"Глав: {len(book.chapters)}. Место чтения запоминается само.")
        self.title.setText(f"{book.title}" + (f" — {book.author}" if book.author else ""))
        self.toc.clear()
        for i, (t, _) in enumerate(book.chapters):
            it = QListWidgetItem(t)
            it.setData(Qt.UserRole, f"ch{i}")
            self.toc.addItem(it)
        self.restyle()
        pos = get_setting("reader_pos", {}).get(path)
        if pos:
            QTimer.singleShot(150, lambda: self.view.verticalScrollBar().setValue(
                int(pos * self.view.verticalScrollBar().maximum())))

    def _html(self) -> str:
        b = self.book
        body = b.html()

        def img(m):
            data = b.images.get(m.group(2))
            if not data:
                return ""
            mt = "image/png" if data[:4] == b"\x89PNG" else ("image/gif" if data[:3] == b"GIF" else "image/jpeg")
            return f'{m.group(1)}="data:{mt};base64,{base64.b64encode(data).decode()}" width="420"'
        body = re.sub(r'(?i)(src|xlink:href)="([^"]+)"', img, body)
        return body

    def restyle(self):
        set_setting("reader_size", self.size.value())
        set_setting("reader_theme", self.theme.currentText())
        if not self.book:
            return
        bg, fg = THEMES[self.theme.currentText()]
        self.view.setStyleSheet(f"QTextBrowser{{background:{bg};color:{fg};border:none;padding:24px 60px;}}")
        self.view.document().setDefaultStyleSheet(
            f"body{{font-family:Georgia,'Times New Roman',serif;font-size:{self.size.value()}px;color:{fg};}}"
            f"p{{margin:0 0 6px 0;text-indent:24px;line-height:150%;}} h1,h2,h3{{text-align:center;margin:24px 0 12px;}}")
        sb = self.view.verticalScrollBar()
        frac = sb.value() / max(1, sb.maximum())
        self.view.setHtml(self._html())
        QTimer.singleShot(50, lambda: sb.setValue(int(frac * sb.maximum())))

    def _progress(self, v: int):
        sb = self.view.verticalScrollBar()
        if sb.maximum():
            self.status.setText(f"Прочитано {100 * v / sb.maximum():.0f}%")
        self._save_timer.start(1200)

    def _save_pos(self):
        if not self.path:
            return
        sb = self.view.verticalScrollBar()
        pos = dict(get_setting("reader_pos", {}))
        pos[self.path] = sb.value() / max(1, sb.maximum())
        set_setting("reader_pos", dict(list(pos.items())[-50:]))

    def convert(self):
        if self.main and self.path:
            self.main.open_tool("ebook_convert", [self.path])


# ============================================================== печать пачкой

class PrintWindow(QMainWindow):
    def __init__(self, files=None, main=None):
        super().__init__()
        self.main = main
        self.setWindowTitle(f"🖨 Печать пачкой — {APP_NAME}")
        self.resize(900, 640)
        root = QWidget()
        lay = QVBoxLayout(root)
        h = QLabel("🖨 Печать пачкой")
        h.setObjectName("h1")
        lay.addWidget(h)
        s = QLabel("Добавь файлы (PDF, Word, Excel, презентации, фото, текст) — они уйдут на принтер одним заданием.")
        s.setObjectName("sub")
        lay.addWidget(s)
        row = QHBoxLayout()
        from .tools_print import PRINTABLE
        self.files = FileList(lambda p: Path(p).suffix.lower() in PRINTABLE.split())
        for text, fn in (("📂 Выбрать файлы", self.add), ("📋 Вставить", self.files.paste),
                         ("✕ Убрать", self.files.remove_selected), ("Очистить", self.files.clear)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(self.files, 1)
        opt = QHBoxLayout()
        opt.addWidget(QLabel("Копий:"))
        self.copies = QSpinBox()
        self.copies.setRange(1, 99)
        opt.addWidget(self.copies)
        opt.addWidget(QLabel("Сторон:"))
        self.duplex = QComboBox()
        self.duplex.addItems(["Одна сторона", "Две стороны (книжный переворот)", "Две стороны (по короткому краю)"])
        opt.addWidget(self.duplex)
        opt.addWidget(QLabel("На листе:"))
        self.per = QComboBox()
        self.per.addItems(["1 страница", "2 страницы", "4 страницы", "Буклет (книжка A5)"])
        opt.addWidget(self.per)
        opt.addStretch(1)
        lay.addLayout(opt)
        go = QPushButton("🖨  Печать — выбрать принтер")
        go.setObjectName("primary")
        go.setMinimumHeight(40)
        go.clicked.connect(self.print_now)
        lay.addWidget(go)
        self.status = QLabel("")
        self.status.setObjectName("sub")
        lay.addWidget(self.status)
        self.setCentralWidget(root)
        if files:
            self.files.add_paths(files)

    def add(self):
        ps, _ = QFileDialog.getOpenFileNames(self, "Что напечатать")
        self.files.add_paths(ps)

    def print_now(self):
        files = self.files.paths()
        if not files:
            info(self, "Добавь файлы для печати.")
            return
        per = self.per.currentText()
        duplex = {0: "", 1: "long", 2: "short"}[self.duplex.currentIndex()]
        if per != "1 страница":
            from .tools_print import booklet, nup, to_pdf_any
            tmp = Path(tempfile.mkdtemp())
            self.status.setText("Готовлю раскладку…")
            QApplication_process()
            ready = []
            for f in files:
                pdf = to_pdf_any(f, tmp)
                dst = tmp / (Path(f).stem + " (печать).pdf")
                if per.startswith("Буклет"):
                    booklet(pdf, dst)
                    duplex = "short"
                else:
                    nup(pdf, dst, int(per[0]))
                ready.append(str(dst))
            files = ready
            if per.startswith("Буклет"):
                self.status.setText("Буклет: печать с двух сторон по короткому краю, потом сложи стопку пополам.")
        ok = share.print_files(self, files, duplex=duplex, copies=self.copies.value())
        if ok:
            self.status.setText(f"✔ Отправлено на принтер: файлов {len(files)}")
            from . import plus
            plus.play("done")


def QApplication_process():
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()


# ============================================================== сканер

class ScannerWindow(QMainWindow):
    def __init__(self, files=None, main=None):
        super().__init__()
        self.main = main
        self.setWindowTitle(f"📠 Сканер в PDF — {APP_NAME}")
        self.resize(960, 700)
        self.pages: list[str] = []
        self.tmp = Path(tempfile.mkdtemp(prefix="officestudio_scan_"))
        root = QWidget()
        lay = QVBoxLayout(root)
        h = QLabel("📠 Сканер в PDF")
        h.setObjectName("h1")
        lay.addWidget(h)
        s = QLabel("Положи лист в сканер и нажми «Сканировать страницу». Повтори для каждой страницы, потом сохрани PDF.")
        s.setObjectName("sub")
        s.setWordWrap(True)
        lay.addWidget(s)
        row = QHBoxLayout()
        self.scan_btn = QPushButton("📠 Сканировать страницу")
        self.scan_btn.setObjectName("primary")
        self.scan_btn.clicked.connect(self.scan)
        row.addWidget(self.scan_btn)
        self.color = QComboBox()
        self.color.addItems(["Цветной", "Оттенки серого", "Чёрно-белый (текст)"])
        row.addWidget(self.color)
        self.dpi = QComboBox()
        self.dpi.addItems(["200 dpi", "300 dpi", "150 dpi"])
        row.addWidget(self.dpi)
        b = QPushButton("🖼 Добавить фото страниц…")
        b.clicked.connect(self.add_photos)
        row.addWidget(b)
        b = QPushButton("✕ Убрать страницу")
        b.clicked.connect(self.remove)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(QPixmap(150, 210).size())
        self.list.setDragDropMode(QListWidget.InternalMove)
        self.list.setSpacing(10)
        lay.addWidget(self.list, 1)
        r2 = QHBoxLayout()
        self.ocr = QCheckBox("Сразу распознать текст (PDF с поиском)")
        self.ocr.setChecked(True)
        r2.addWidget(self.ocr)
        r2.addStretch(1)
        b = QPushButton("💾 Сохранить PDF")
        b.setObjectName("primary")
        b.clicked.connect(self.save)
        r2.addWidget(b)
        lay.addLayout(r2)
        self.status = QLabel("")
        self.status.setObjectName("sub")
        lay.addWidget(self.status)
        self.setCentralWidget(root)
        for f in files or []:
            self._add(f)

    def _add(self, path: str):
        self.pages.append(path)
        it = QListWidgetItem(QIcon(QPixmap(path).scaled(150, 210, Qt.KeepAspectRatio, Qt.SmoothTransformation)),
                             f"Стр. {self.list.count() + 1}")
        it.setData(Qt.UserRole, path)
        self.list.addItem(it)

    def ordered(self) -> list[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def scan(self):
        if sys.platform != "win32":
            info(self, "Сканер работает в Windows.")
            return
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            dlg = win32com.client.Dispatch("WIA.CommonDialog")
            intent = {"Цветной": 1, "Оттенки серого": 2, "Чёрно-белый (текст)": 4}[self.color.currentText()]
            # 1 = сканер; окно выбора устройства покажется, если сканеров несколько
            img = dlg.ShowAcquireImage(1, intent, 0, "{B96B3CAE-0728-11D3-9D7B-0000F81EF32E}", False, True, False)
            if img is None:
                return
            p = self.tmp / f"скан_{len(self.pages) + 1:03d}.png"
            img.SaveFile(str(p))
            self._add(str(p))
            self.status.setText(f"Страниц: {len(self.pages)}")
        except Exception as e:
            msg = str(e)
            if "0x80210015" in msg or "no device" in msg.lower() or "-2145320939" in msg:
                msg = "Сканер не найден. Проверь, что он включён, подключён и драйвер установлен."
            QMessageBox.warning(self, APP_NAME, f"Не получилось отсканировать: {msg}")

    def add_photos(self):
        ps, _ = QFileDialog.getOpenFileNames(self, "Фото страниц", "", "Картинки (*.jpg *.jpeg *.png *.heic *.tif *.bmp)")
        for p in ps:
            if p.lower().endswith((".heic", ".heif")):
                from .tools_scan import open_image
                dst = self.tmp / (Path(p).stem + ".png")
                open_image(p).save(dst)
                p = str(dst)
            self._add(p)

    def remove(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))

    def save(self):
        pages = self.ordered()
        if not pages:
            info(self, "Сначала отсканируй или добавь страницы.")
            return
        dst, _ = QFileDialog.getSaveFileName(self, "Сохранить PDF", str(Path.home() / "Documents" / "Скан.pdf"),
                                             "PDF (*.pdf)")
        if not dst:
            return
        from .core import RunContext, TOOLS, coerce_params
        self.status.setText("Собираю PDF…")
        w = Worker(lambda: None)

        def job():
            t = TOOLS["images_to_pdf"]
            ctx = RunContext(pages, coerce_params(t, {}), outdir=str(self.tmp), log=w.log.emit)
            outs = t.run(ctx)
            src = outs[0]
            if self.ocr.isChecked():
                o = TOOLS["ocr"]
                ctx2 = RunContext([src], coerce_params(o, {"output": "PDF с поиском"}), outdir=str(self.tmp),
                                  log=w.log.emit, progress_cb=w.progress.emit)
                src = o.run(ctx2)[0]
            import shutil
            shutil.copy2(src, dst)
            return dst

        w.fn = job
        w.log.connect(self.status.setText)
        w.done.connect(lambda p: (self.status.setText(f"✔ Сохранено: {p}"), open_path(p)))
        w.failed.connect(lambda m: QMessageBox.warning(self, APP_NAME, m.split("\n")[0]))
        self._w = w
        w.start()
