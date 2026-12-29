"""Группы 12 и 13: редактор PDF с подписью, печатью и скрытием данных."""
from __future__ import annotations

import io
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox,
    QSplitter, QToolBar, QVBoxLayout, QWidget,
)

from ..ai_panel import AIPanel
from ..core import APP_NAME, UserError, find_font_file, push_recent


class SignaturePad(QDialog):
    """Нарисуй подпись мышкой (или загрузи картинку) — сохраняется один раз и потом ставится везде."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Моя подпись")
        self.resize(640, 360)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Нарисуй подпись мышкой в белом поле:"))
        self.canvas = _Canvas()
        lay.addWidget(self.canvas, 1)
        row = QHBoxLayout()
        b1 = QPushButton("Очистить")
        b1.clicked.connect(self.canvas.clear)
        b2 = QPushButton("Загрузить картинку подписи…")
        b2.clicked.connect(self.load)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        ok = QPushButton("Сохранить подпись")
        ok.setObjectName("primary")
        ok.clicked.connect(self.save)
        row.addWidget(ok)
        lay.addLayout(row)
        self.loaded: QImage | None = None

    def load(self):
        p, _ = QFileDialog.getOpenFileName(self, "Картинка подписи", "", "Картинки (*.png *.jpg *.jpeg)")
        if p:
            self.loaded = QImage(p)
            self.canvas.bg = self.loaded
            self.canvas.update()

    def save(self):
        from ..tools_scan import sign_dir
        img = self.canvas.export() if self.loaded is None else self.loaded
        if img is None or img.isNull():
            QMessageBox.information(self, APP_NAME, "Сначала нарисуй подпись.")
            return
        img.save(str(sign_dir() / "подпись.png"))
        self.accept()


class _Canvas(QWidget):
    def __init__(self):
        super().__init__()
        self.strokes: list[list[QPointF]] = []
        self.bg: QImage | None = None
        self.setMinimumHeight(220)

    def clear(self):
        self.strokes, self.bg = [], None
        self.update()

    def mousePressEvent(self, e):
        self.strokes.append([e.position()])

    def mouseMoveEvent(self, e):
        if self.strokes:
            self.strokes[-1].append(e.position())
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        if self.bg is not None:
            p.drawImage(QRectF(self.rect()).adjusted(20, 20, -20, -20), self.bg)
        self._draw(p)

    def _draw(self, p, offset=QPointF(0, 0)):
        p.setPen(QPen(QColor("#10227a"), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for s in self.strokes:
            if len(s) > 1:
                path = QPainterPath(s[0] - offset)
                for pt in s[1:]:
                    path.lineTo(pt - offset)
                p.drawPath(path)

    def export(self) -> QImage | None:
        pts = [pt for s in self.strokes for pt in s]
        if not pts:
            return None
        x0, y0 = min(p.x() for p in pts) - 8, min(p.y() for p in pts) - 8
        x1, y1 = max(p.x() for p in pts) + 8, max(p.y() for p in pts) + 8
        img = QImage(int((x1 - x0) * 2), int((y1 - y0) * 2), QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(2, 2)
        self._draw(p, QPointF(x0, y0))
        p.end()
        return img


class PageView(QLabel):
    """Страница PDF; мышью рисуются рамки, линии и ставятся объекты."""
    rect_done = Signal(QRectF)
    point_done = Signal(QPointF)
    stroke_done = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.mode = "view"
        self.zoom = 1.5
        self.start: QPoint | None = None
        self.cur: QPoint | None = None
        self.points: list[QPoint] = []
        self.setMouseTracking(True)

    def to_pdf(self, pt: QPoint) -> QPointF:
        pm = self.pixmap()
        if pm is None or pm.isNull():
            return QPointF(pt)
        ox = (self.width() - pm.width()) / 2
        oy = (self.height() - pm.height()) / 2
        return QPointF((pt.x() - ox) / self.zoom, (pt.y() - oy) / self.zoom)

    def mousePressEvent(self, e):
        if self.mode == "view":
            return
        self.start = self.cur = e.position().toPoint()
        self.points = [self.start]

    def mouseMoveEvent(self, e):
        if self.start is not None:
            self.cur = e.position().toPoint()
            if self.mode == "pen":
                self.points.append(self.cur)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.start is None:
            return
        end = e.position().toPoint()
        a, b = self.to_pdf(self.start), self.to_pdf(end)
        if self.mode in ("text", "note", "image", "sign", "stamp"):
            self.point_done.emit(a)
        elif self.mode == "pen":
            self.stroke_done.emit([self.to_pdf(p) for p in self.points])
        else:
            r = QRectF(a, b).normalized()
            if r.width() > 3 and r.height() > 3:
                self.rect_done.emit(r)
        self.start = self.cur = None
        self.points = []
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.start is None or self.cur is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        col = {"highlight": QColor(255, 230, 0, 110), "redact": QColor(0, 0, 0, 160), "rect": QColor(99, 102, 241, 50)}
        if self.mode == "pen":
            p.setPen(QPen(QColor("#e11d48"), 2.5))
            for a, b in zip(self.points, self.points[1:]):
                p.drawLine(a, b)
        elif self.mode in col:
            p.setPen(QPen(QColor("#6366f1"), 1.5, Qt.DashLine))
            p.setBrush(col[self.mode])
            p.drawRect(QRect(self.start, self.cur).normalized())


class PdfEditor(QMainWindow):
    def __init__(self, files: list[str] | None = None, main=None):
        super().__init__()
        self.main = main
        self.doc = None
        self.path: str | None = None
        self.page_i = 0
        self.undo: list[bytes] = []
        self.modified = False
        self.resize(1360, 900)
        self.setWindowTitle(f"🖊 Редактор PDF — {APP_NAME}")

        self.thumbs = QListWidget()
        self.thumbs.setMaximumWidth(170)
        self.thumbs.currentRowChanged.connect(self.go_page)
        self.view = PageView()
        self.view.rect_done.connect(self.on_rect)
        self.view.point_done.connect(self.on_point)
        self.view.stroke_done.connect(self.on_stroke)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.view)
        sc.setStyleSheet("QScrollArea { background: #3b3f52; }")
        self.ai = AIPanel(
            [("Скрыть данные", "Найди и зачерни телефоны, email, адреса, номера документов и счетов"),
             ("Кратко", "Кратко перескажи документ"),
             ("Найти ошибки", "Найди ошибки и неточности в тексте"),
             ("Перевести", "Переведи текущую страницу на английский")],
            self._ai_prompt, self._ai_answer,
            "ИИ читает документ, отвечает на вопросы и сам зачёркивает или скрывает то, что попросишь.")
        split = QSplitter()
        split.addWidget(self.thumbs)
        split.addWidget(sc)
        split.addWidget(self.ai)
        split.setSizes([160, 900, 320])
        self.setCentralWidget(split)
        self._toolbar()
        self.status = QLabel("Открой PDF: кнопка «Открыть» или перетащи файл в окно.")
        self.statusBar().addWidget(self.status)
        self.setAcceptDrops(True)
        if files:
            self.open_file(files[0])

    # ------------------------------------------------------------ панель
    def _toolbar(self):
        t = QToolBar()
        self.addToolBar(t)
        for text, fn, sc in (("📂 Открыть", self.open_dialog, "Ctrl+O"), ("💾 Сохранить", self.save, "Ctrl+S"),
                             ("Сохранить как…", self.save_as, "Ctrl+Shift+S"), ("↶ Отменить", self.undo_last, "Ctrl+Z")):
            a = QAction(text, self)
            a.triggered.connect(fn)
            a.setShortcut(sc)
            t.addAction(a)
        from .. import share
        share.editor_actions(self, t, self._send_file)
        t.addSeparator()
        for text, fn in (("◀", lambda: self.go_page(self.page_i - 1)), ("▶", lambda: self.go_page(self.page_i + 1)),
                         ("－", lambda: self.set_zoom(-0.25)), ("＋", lambda: self.set_zoom(0.25))):
            a = QAction(text, self)
            a.triggered.connect(fn)
            t.addAction(a)
        self.addToolBarBreak()
        t2 = QToolBar("Инструменты")
        self.addToolBar(t2)
        grp = QActionGroup(self)
        grp.setExclusive(True)
        for mode, text, tip in (("view", "✋ Просмотр", "Просто смотреть"), ("text", "T Текст", "Щёлкни, где вписать текст"),
                                ("highlight", "🖍 Маркер", "Выдели область маркером"),
                                ("rect", "▭ Рамка", "Обведи область рамкой"), ("pen", "✏ Карандаш", "Рисуй от руки"),
                                ("note", "💬 Заметка", "Щёлкни, где оставить комментарий"),
                                ("redact", "⬛ Скрыть данные", "Обведи, что зачернить навсегда"),
                                ("image", "🖼 Картинка", "Щёлкни, где вставить картинку"),
                                ("sign", "✍ Подпись", "Щёлкни, где поставить подпись"),
                                ("stamp", "🔵 Печать", "Щёлкни, где поставить печать")):
            a = QAction(text, self)
            a.setCheckable(True)
            a.setToolTip(tip)
            a.triggered.connect(lambda _=False, m=mode, tp=tip: self.set_mode(m, tp))
            grp.addAction(a)
            t2.addAction(a)
            if mode == "view":
                a.setChecked(True)
        t2.addSeparator()
        for text, fn in (("🔁 Заменить текст", self.replace_text), ("✍ Нарисовать подпись", self.new_signature),
                         ("🧹 Убрать пометки со страницы", self.clear_annots)):
            a = QAction(text, self)
            a.triggered.connect(fn)
            t2.addAction(a)

    def set_mode(self, m, tip):
        self.view.mode = m
        self.view.setCursor(Qt.ArrowCursor if m == "view" else Qt.CrossCursor)
        self.status.setText(tip)
        if m == "sign":
            from ..tools_scan import sign_dir
            if not (sign_dir() / "подпись.png").exists():
                self.new_signature()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".pdf"):
                self.open_file(u.toLocalFile())
                break

    # ------------------------------------------------------------ документ
    def open_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, "Открыть PDF", "", "PDF (*.pdf)")
        if p:
            self.open_file(p)

    def open_file(self, p: str):
        import pymupdf
        if not self.confirm_discard():
            return
        try:
            d = pymupdf.open(p)
            if d.needs_pass:
                pw, ok = QInputDialog.getText(self, "Пароль", "PDF защищён. Пароль:", QLineEdit.Password)
                if not ok or not d.authenticate(pw):
                    QMessageBox.warning(self, APP_NAME, "Неверный пароль.")
                    return
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не открылся: {e}")
            return
        self.doc, self.path, self.page_i = d, p, 0
        self.undo.clear()
        self.modified = False
        push_recent("recent_files", [p])
        self.refresh_thumbs()
        self.render()
        self.setWindowTitle(f"🖊 {Path(p).name} — {APP_NAME}")

    def refresh_thumbs(self):
        from PySide6.QtGui import QIcon
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        if self.doc is None:
            return
        for i, page in enumerate(self.doc):
            pix = page.get_pixmap(dpi=18)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
            it = QListWidgetItem(QIcon(QPixmap.fromImage(img)), f"{i + 1}")
            self.thumbs.addItem(it)
        from PySide6.QtCore import QSize
        self.thumbs.setIconSize(QSize(110, 150))
        self.thumbs.setCurrentRow(self.page_i)
        self.thumbs.blockSignals(False)

    def render(self):
        if self.doc is None:
            return
        page = self.doc[self.page_i]
        pix = page.get_pixmap(matrix=__import__("pymupdf").Matrix(self.view.zoom, self.view.zoom), annots=True)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                     QImage.Format_RGBA8888 if pix.alpha else QImage.Format_RGB888).copy()
        self.view.setPixmap(QPixmap.fromImage(img))
        self.status.setText(f"Страница {self.page_i + 1} из {self.doc.page_count}" + ("   • есть несохранённые изменения" if self.modified else ""))

    def go_page(self, i: int):
        if self.doc is None:
            return
        i = max(0, min(self.doc.page_count - 1, i))
        if i != self.page_i:
            self.page_i = i
            self.thumbs.blockSignals(True)
            self.thumbs.setCurrentRow(i)
            self.thumbs.blockSignals(False)
        self.render()

    def set_zoom(self, d):
        self.view.zoom = max(0.5, min(4.0, self.view.zoom + d))
        self.render()

    def snapshot(self):
        if self.doc is not None:
            self.undo.append(self.doc.tobytes())
            self.undo = self.undo[-25:]
            self.modified = True

    def undo_last(self):
        import pymupdf
        if not self.undo:
            return
        self.doc = pymupdf.open("pdf", self.undo.pop())
        self.render()
        self.refresh_thumbs()

    def need_doc(self) -> bool:
        if self.doc is None:
            QMessageBox.information(self, APP_NAME, "Сначала открой PDF.")
            return False
        return True

    # ------------------------------------------------------------ действия
    def _font_kw(self):
        f = find_font_file()
        return {"fontfile": f, "fontname": "F0"} if f else {}

    def on_point(self, pt: QPointF):
        import pymupdf
        if not self.need_doc():
            return
        page = self.doc[self.page_i]
        m = self.view.mode
        if m == "text":
            text, ok = QInputDialog.getMultiLineText(self, "Текст", "Что вписать:")
            if not ok or not text.strip():
                return
            size, ok = QInputDialog.getInt(self, "Текст", "Размер шрифта:", 12, 6, 72)
            if not ok:
                return
            self.snapshot()
            lines = text.split("\n")
            w = max(len(l) for l in lines) * size * 0.6 + 10
            h = len(lines) * size * 1.35 + 6
            page.insert_textbox(pymupdf.Rect(pt.x(), pt.y(), pt.x() + w, pt.y() + h), text, fontsize=size,
                                color=(0.05, 0.05, 0.3), **self._font_kw())
        elif m == "note":
            text, ok = QInputDialog.getMultiLineText(self, "Заметка", "Текст комментария:")
            if not ok or not text.strip():
                return
            self.snapshot()
            a = page.add_text_annot(pymupdf.Point(pt.x(), pt.y()), text, icon="Comment")
            a.set_info(title="Office Studio")
            a.update()
        elif m in ("image", "sign", "stamp"):
            data = self._object_image(m)
            if data is None:
                return
            img = QImage.fromData(data)
            wdef = {"image": 200, "sign": 140, "stamp": 110}[m]
            w, ok = QInputDialog.getInt(self, "Размер", "Ширина на странице (пт):", wdef, 20, 600)
            if not ok:
                return
            h = w * img.height() / max(1, img.width())
            self.snapshot()
            page.insert_image(pymupdf.Rect(pt.x() - w / 2, pt.y() - h / 2, pt.x() + w / 2, pt.y() + h / 2), stream=data)
        self.render()

    def _object_image(self, m) -> bytes | None:
        from ..tools_scan import make_stamp, sign_dir
        if m == "image":
            p, _ = QFileDialog.getOpenFileName(self, "Картинка", "", "Картинки (*.png *.jpg *.jpeg *.bmp *.webp)")
            return Path(p).read_bytes() if p else None
        if m == "sign":
            sp = sign_dir() / "подпись.png"
            if not sp.exists():
                self.new_signature()
            return sp.read_bytes() if sp.exists() else None
        dlg = QDialog(self)
        dlg.setWindowTitle("Печать")
        f = QFormLayout(dlg)
        a, b = QLineEdit(getattr(self, "_stamp_a", "")), QLineEdit(getattr(self, "_stamp_b", "ПЕЧАТЬ"))
        a.setPlaceholderText("ООО «Ромашка» • г. Минск")
        f.addRow("Текст по кругу:", a)
        f.addRow("Текст в центре:", b)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        f.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return None
        self._stamp_a, self._stamp_b = a.text(), b.text()
        buf = io.BytesIO()
        make_stamp(a.text() or "ОРГАНИЗАЦИЯ", b.text()).save(buf, "PNG")
        return buf.getvalue()

    def on_rect(self, r: QRectF):
        import pymupdf
        if not self.need_doc():
            return
        page = self.doc[self.page_i]
        rect = pymupdf.Rect(r.left(), r.top(), r.right(), r.bottom())
        self.snapshot()
        m = self.view.mode
        if m == "highlight":
            words = page.get_text("words", clip=rect)
            if words:
                quads = [pymupdf.Rect(w[:4]).quad for w in words if pymupdf.Rect(w[:4]).intersects(rect)]
                a = page.add_highlight_annot(quads)
            else:
                a = page.add_rect_annot(rect)
                a.set_colors(stroke=None, fill=(1, 0.92, 0.2))
                a.set_opacity(0.4)
            a.update()
        elif m == "rect":
            a = page.add_rect_annot(rect)
            a.set_colors(stroke=(0.88, 0.11, 0.28))
            a.set_border(width=2)
            a.update()
        elif m == "redact":
            page.add_redact_annot(rect, fill=(0, 0, 0))
            page.apply_redactions()
            self.status.setText("Данные удалены из файла навсегда (не просто закрашены).")
        self.render()

    def on_stroke(self, pts: list):
        import pymupdf
        if not self.need_doc() or len(pts) < 2:
            return
        self.snapshot()
        page = self.doc[self.page_i]
        a = page.add_ink_annot([[(p.x(), p.y()) for p in pts]])
        a.set_colors(stroke=(0.88, 0.11, 0.28))
        a.set_border(width=2)
        a.update()
        self.render()

    def clear_annots(self):
        if not self.need_doc():
            return
        self.snapshot()
        page = self.doc[self.page_i]
        for a in list(page.annots() or []):
            page.delete_annot(a)
        self.render()

    def new_signature(self):
        SignaturePad(self).exec()

    def replace_text(self):
        import pymupdf
        if not self.need_doc():
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Заменить текст в PDF")
        f = QFormLayout(dlg)
        a, b = QLineEdit(), QLineEdit()
        f.addRow("Найти:", a)
        f.addRow("Заменить на:", b)
        note = QLabel("Старый текст удаляется из файла, новый вписывается на его место похожим шрифтом.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        f.addRow(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        f.addRow(bb)
        if dlg.exec() != QDialog.Accepted or not a.text():
            return
        n = self.do_replace(a.text(), b.text())
        QMessageBox.information(self, APP_NAME, f"Заменено: {n}")

    def do_replace(self, old: str, new: str, redact_only: bool = False) -> int:
        import pymupdf
        found = [(page, page.search_for(old)) for page in self.doc]
        found = [(pg, hits) for pg, hits in found if hits]
        if not found:
            return 0
        self.snapshot()
        n = 0
        kw = self._font_kw()
        font = pymupdf.Font(fontfile=kw["fontfile"]) if kw else pymupdf.Font("helv")
        for page, hits in found:
            for r in hits:
                page.add_redact_annot(r, fill=(0, 0, 0) if redact_only else (1, 1, 1))
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
            if not redact_only and new:
                for r in hits:
                    size = max(5.0, r.height * 0.78)
                    # новый текст длиннее старого — уменьшаем шрифт, чтобы не налез на соседние слова
                    width = font.text_length(new, fontsize=size)
                    if width > r.width * 1.05:
                        size = max(4.0, size * r.width * 1.05 / width)
                    page.insert_text((r.x0, r.y1 - r.height * 0.22), new, fontsize=size, **kw)
            n += len(hits)
        self.render()
        return n

    # ------------------------------------------------------------ сохранение
    def confirm_discard(self) -> bool:
        if not self.modified or self.doc is None:
            return True
        r = QMessageBox.question(self, APP_NAME, "Сохранить изменения в PDF?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save_as()
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        e.accept() if self.confirm_discard() else e.ignore()

    def save(self):
        self.save_as()

    def _send_file(self) -> str:
        if not self.need_doc():
            return ""
        if not self.modified and self.path and Path(self.path).exists():
            return self.path
        from .. import share
        out = share.outgoing_path(Path(self.path).stem + ".pdf")
        self.doc.save(str(out), garbage=3, deflate=True)
        return str(out)

    def save_as(self) -> bool:
        if not self.need_doc():
            return False
        from ..core import unique_path
        start = str(unique_path(Path(self.path).with_name(Path(self.path).stem + " (изменён).pdf")))
        p, _ = QFileDialog.getSaveFileName(self, "Сохранить PDF", start, "PDF (*.pdf)")
        if not p:
            return False
        try:
            if Path(p).exists():
                try:
                    from ..history import snapshot
                    snapshot(p, "перед сохранением")
                except Exception:
                    pass
            if Path(p).resolve() == Path(self.path).resolve():
                data = self.doc.tobytes(garbage=3, deflate=True)
                self.doc.close()
                Path(p).write_bytes(data)
                import pymupdf
                self.doc = pymupdf.open(p)
            else:
                self.doc.save(p, garbage=3, deflate=True)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не сохранилось: {e}")
            return False
        self.modified = False
        push_recent("recent_outputs", [p])
        self.status.setText(f"Сохранено: {p}")
        if self.main:
            self.main.refresh_recent()
            self.main.toast("✔ PDF сохранён")
        return True

    # ------------------------------------------------------------ ИИ
    def _ai_prompt(self, request: str):
        text = ""
        if self.doc is not None:
            for i, page in enumerate(self.doc):
                text += f"\n--- Страница {i + 1} ---\n" + page.get_text()
                if len(text) > 50000:
                    break
        system = ("Ты ИИ в редакторе PDF. Ответь ТОЛЬКО JSON: {\"redact\": [\"точные фрагменты текста, которые нужно "
                  "скрыть\"], \"replace\": [[\"было\", \"стало\"]], \"answer\": \"ответ пользователю по-русски\"}. "
                  "Фрагменты копируй из документа буква в букву. Если ничего менять не нужно — пустые списки.")
        return system, f"Текущая страница: {self.page_i + 1}\nДокумент:{text or ' (не открыт)'}\n\nПросьба: {request}"

    def _ai_answer(self, ans: str, request: str):
        from ..ai import extract_json
        data = extract_json(ans)
        if self.doc is None:
            return data.get("answer", "Сначала открой PDF.")
        done = []
        red = [s for s in data.get("redact", []) if isinstance(s, str) and s.strip()]
        n = 0
        for s in red:
            n += self.do_replace(s, "", redact_only=True)
        if red:
            done.append(f"Скрыто фрагментов: {n}")
        for pair in data.get("replace", []):
            if isinstance(pair, list) and len(pair) == 2 and pair[0]:
                k = self.do_replace(str(pair[0]), str(pair[1]))
                done.append(f"«{pair[0]}» → «{pair[1]}»: {k}")
        msg = data.get("answer", "")
        if done:
            msg = "✔ " + "; ".join(done) + "\n\nСохрани файл, чтобы изменения остались. Отменить — Ctrl+Z.\n\n" + msg
        return msg
