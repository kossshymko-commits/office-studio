"""Группа 11: презентации (PowerPoint)."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QToolBar, QVBoxLayout, QWidget,
)

from ..ai_panel import AIPanel
from ..core import APP_NAME, push_recent

THEMES = {
    "Синяя": ("#1f3c88", "#ffffff", "#ffd166"),
    "Тёмная": ("#16181d", "#f1f1f1", "#4f7cff"),
    "Светлая": ("#ffffff", "#1d2030", "#3d6bff"),
    "Зелёная": ("#0f5132", "#ffffff", "#9be15d"),
    "Бордовая": ("#5c1a2b", "#ffffff", "#ffb4a2"),
    "Минимализм": ("#f4f1ea", "#222222", "#c0392b"),
}
LAYOUTS = ["Титульный", "Заголовок и текст", "Только заголовок", "Картинка и текст", "Два столбца"]


@dataclass
class SlideData:
    title: str = ""
    body: str = ""            # пункты, каждый с новой строки
    notes: str = ""
    layout: str = "Заголовок и текст"
    image: str = ""
    src_index: int | None = None  # номер слайда в открытом файле (чтобы сохранить его оформление)


def build_pptx(slides: list[SlideData], theme: str, path: str, base: str | None = None) -> None:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Emu, Inches, Pt
    bg, fg, acc = THEMES.get(theme, THEMES["Синяя"])
    rgb = lambda h: RGBColor.from_string(h.lstrip("#").upper())

    if base:
        prs = Presentation(base)
        src = list(prs.slides)
        # переставляем и удаляем исходные слайды
        sldIdLst = prs.slides._sldIdLst
        ids = list(sldIdLst)
        for el in ids:
            sldIdLst.remove(el)
        used = set()
        for s in slides:
            if s.src_index is not None and s.src_index < len(ids) and s.src_index not in used:
                sldIdLst.append(ids[s.src_index])
                used.add(s.src_index)
            else:
                s.src_index = None
        for i, el in enumerate(ids):
            if i not in used:
                try:
                    prs.part.drop_rel(el.rId)
                except Exception:
                    pass
        # тексты исходных слайдов
        order = [s for s in slides if s.src_index is not None]
        for s, sl in zip(order, prs.slides):
            _set_texts(sl, s)
        # новые слайды — в конец, с макетом «Заголовок и объект»
        for s in slides:
            if s.src_index is None:
                lay = prs.slide_layouts[1 if len(prs.slide_layouts) > 1 else 0]
                sl = prs.slides.add_slide(lay)
                _set_texts(sl, s)
        prs.save(path)
        return

    prs = Presentation()
    prs.core_properties.category = "OfficeStudio"
    prs.core_properties.keywords = theme
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    W, H = prs.slide_width, prs.slide_height
    blank = prs.slide_layouts[6]
    for s in slides:
        sl = prs.slides.add_slide(blank)
        fill = sl.background.fill
        fill.solid()
        fill.fore_color.rgb = rgb(bg)
        title_only = s.layout in ("Титульный", "Только заголовок")
        if s.layout == "Титульный":
            tb = sl.shapes.add_textbox(Inches(0.8), Inches(2.4), W - Inches(1.6), Inches(1.6))
            _para(tb.text_frame, s.title, 44, rgb(fg), True, center=True)
            bar = sl.shapes.add_shape(1, Inches(5.9), Inches(4.05), Inches(1.5), Inches(0.08))
            bar.fill.solid(); bar.fill.fore_color.rgb = rgb(acc); bar.line.fill.background()
            if s.body.strip():
                sb = sl.shapes.add_textbox(Inches(0.8), Inches(4.3), W - Inches(1.6), Inches(1.2))
                _para(sb.text_frame, s.body.strip().splitlines()[0], 22, rgb(fg), False, center=True)
        else:
            tb = sl.shapes.add_textbox(Inches(0.7), Inches(0.45), W - Inches(1.4), Inches(1.1))
            _para(tb.text_frame, s.title, 34, rgb(fg), True)
            bar = sl.shapes.add_shape(1, Inches(0.72), Inches(1.45), Inches(1.2), Inches(0.07))
            bar.fill.solid(); bar.fill.fore_color.rgb = rgb(acc); bar.line.fill.background()
            lines = [l.strip().lstrip("-•* ").strip() for l in s.body.splitlines() if l.strip()]
            if not title_only and lines:
                left, width = Inches(0.8), W - Inches(1.6)
                if s.layout == "Картинка и текст" and s.image and Path(s.image).exists():
                    width = W / 2 - Inches(1.0)
                    sl.shapes.add_picture(s.image, W / 2 + Inches(0.1), Inches(1.9), width=W / 2 - Inches(0.9))
                if s.layout == "Два столбца":
                    half = (len(lines) + 1) // 2
                    for k, chunk in enumerate((lines[:half], lines[half:])):
                        bx = sl.shapes.add_textbox(Inches(0.8) + k * (W / 2 - Inches(0.4)), Inches(1.9),
                                                   W / 2 - Inches(1.2), H - Inches(2.6))
                        _bullets(bx.text_frame, chunk, rgb(fg), rgb(acc))
                else:
                    bx = sl.shapes.add_textbox(left, Inches(1.9), width, H - Inches(2.6))
                    _bullets(bx.text_frame, lines, rgb(fg), rgb(acc))
            elif s.image and Path(s.image).exists():
                sl.shapes.add_picture(s.image, Inches(2.5), Inches(1.9), height=H - Inches(2.5))
        if s.notes:
            sl.notes_slide.notes_text_frame.text = s.notes
    prs.save(path)


def _para(tf, text, size, color, bold, center=False):
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Pt
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = PP_ALIGN.CENTER if center else PP_ALIGN.LEFT
    for r in p.runs:
        r.font.size, r.font.bold = Pt(size), bold
        r.font.color.rgb = color


def _bullets(tf, lines, color, acc):
    from pptx.util import Pt
    tf.word_wrap = True
    size = 24 if len(lines) <= 5 else 20 if len(lines) <= 8 else 16
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        r1 = p.add_run()
        r1.text = "■  "
        r1.font.size = Pt(size * 0.6)
        r1.font.color.rgb = acc
        r2 = p.add_run()
        r2.text = line
        r2.font.size = Pt(size)
        r2.font.color.rgb = color
        p.space_after = Pt(10)


def _set_texts(sl, s: SlideData):
    title_shape = sl.shapes.title
    if title_shape is not None:
        title_shape.text_frame.text = s.title
    body = None
    for sh in sl.placeholders:
        if sh.placeholder_format.idx != 0 and sh.has_text_frame:
            body = sh
            break
    if body is None:
        for sh in sl.shapes:
            if sh.has_text_frame and sh is not title_shape and sh.text_frame.text.strip():
                body = sh
                break
    if body is not None and s.body is not None:
        tf = body.text_frame
        lines = [l for l in s.body.splitlines() if l.strip()] or [""]
        tf.text = lines[0]
        for l in lines[1:]:
            tf.add_paragraph().text = l
    if s.notes:
        sl.notes_slide.notes_text_frame.text = s.notes


def read_pptx(path: str) -> list[SlideData]:
    return read_pptx_ex(path)[0]


def read_pptx_ex(path: str) -> tuple[list[SlideData], str | None]:
    """Возвращает слайды и тему, если файл сделан в Office Studio (тогда его можно пересобрать целиком)."""
    from pptx import Presentation
    prs = Presentation(path)
    ours = prs.core_properties.category == "OfficeStudio"
    theme = prs.core_properties.keywords if ours and prs.core_properties.keywords in THEMES else None
    out = []
    for i, sl in enumerate(prs.slides):
        texts = [sh for sh in sl.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        title_shape = sl.shapes.title if sl.shapes.title is not None else (texts[0] if ours and texts else None)
        title = title_shape.text_frame.text.strip() if title_shape is not None else ""
        body = []
        for sh in texts:
            if sh is title_shape:
                continue
            for para in sh.text_frame.paragraphs:
                t = para.text.replace("■", "").strip()
                if t:
                    body.append(t)
        notes = sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ""
        layout = "Заголовок и текст"
        if ours and i == 0 and len(body) <= 1:
            layout = "Титульный"
        pics = [sh for sh in sl.shapes if sh.shape_type == 13]
        out.append(SlideData(title=title, body="\n".join(body), notes=notes, layout=layout,
                             src_index=None if ours else i))
        if ours and pics:
            out[-1].layout = "Картинка и текст"
    return out, (theme or ("Синяя" if ours else None))


def export_images(pptx: str, folder: Path, dpi: int = 110, log=print) -> list[str]:
    import tempfile
    import pymupdf
    from ..office_engine import to_pdf
    folder.mkdir(parents=True, exist_ok=True)
    pdf = Path(tempfile.mkdtemp()) / "slides.pdf"
    to_pdf(pptx, pdf, log)
    outs = []
    with pymupdf.open(pdf) as d:
        for i, page in enumerate(d):
            p = folder / f"слайд_{i + 1:03d}.png"
            page.get_pixmap(dpi=dpi).save(p)
            outs.append(str(p))
    return outs


def images_to_video(images: list[str], out: str, seconds: float = 4.0, fps: int = 25, fade: float = 0.6) -> str:
    import cv2
    import numpy as np
    frames = [cv2.imread(p) for p in images]
    frames = [f for f in frames if f is not None]
    if not frames:
        raise RuntimeError("нет кадров")
    h, w = 1080, 1920
    def fit(img):
        ih, iw = img.shape[:2]
        k = min(w / iw, h / ih)
        img = cv2.resize(img, (int(iw * k), int(ih * k)), interpolation=cv2.INTER_AREA)
        canvas = np.zeros((h, w, 3), np.uint8)
        y, x = (h - img.shape[0]) // 2, (w - img.shape[1]) // 2
        canvas[y:y + img.shape[0], x:x + img.shape[1]] = img
        return canvas
    frames = [fit(f) for f in frames]
    vw = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    hold, fd = int(seconds * fps), int(fade * fps)
    for i, f in enumerate(frames):
        for _ in range(max(1, hold - fd)):
            vw.write(f)
        if i + 1 < len(frames) and fd:
            nxt = frames[i + 1]
            for k in range(fd):
                a = (k + 1) / (fd + 1)
                vw.write(cv2.addWeighted(f, 1 - a, nxt, a, 0))
    vw.release()
    return out


class SlidePreview(QWidget):
    def __init__(self):
        super().__init__()
        self.slide: SlideData | None = None
        self.theme = "Синяя"
        self.setMinimumHeight(260)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W = self.width()
        H = W * 7.5 / 13.333
        if H > self.height():
            H = self.height()
            W = H * 13.333 / 7.5
        x0, y0 = (self.width() - W) / 2, (self.height() - H) / 2
        bg, fg, acc = THEMES.get(self.theme, THEMES["Синяя"])
        p.fillRect(QRectF(x0, y0, W, H), QColor(bg))
        s = self.slide
        if not s:
            return
        k = W / 13.333
        f = QFont("Segoe UI")
        p.setPen(QColor(fg))
        if s.layout == "Титульный":
            f.setPointSizeF(max(8, 44 * k / 96 * 1.33))
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(x0 + 0.8 * k, y0 + 2.4 * k, W - 1.6 * k, 1.6 * k), Qt.AlignCenter | Qt.TextWordWrap, s.title)
            p.fillRect(QRectF(x0 + 5.9 * k, y0 + 4.05 * k, 1.5 * k, 0.08 * k), QColor(acc))
            if s.body.strip():
                f.setBold(False)
                f.setPointSizeF(max(6, 22 * k / 96 * 1.33))
                p.setFont(f)
                p.drawText(QRectF(x0 + 0.8 * k, y0 + 4.3 * k, W - 1.6 * k, 1.2 * k), Qt.AlignCenter | Qt.TextWordWrap,
                           s.body.strip().splitlines()[0])
            return
        f.setPointSizeF(max(8, 34 * k / 96 * 1.33))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(x0 + 0.7 * k, y0 + 0.45 * k, W - 1.4 * k, 1.1 * k), Qt.AlignLeft | Qt.AlignVCenter, s.title)
        p.fillRect(QRectF(x0 + 0.72 * k, y0 + 1.45 * k, 1.2 * k, 0.07 * k), QColor(acc))
        lines = [l.strip().lstrip("-•* ") for l in s.body.splitlines() if l.strip()]
        f.setBold(False)
        sz = 24 if len(lines) <= 5 else 20 if len(lines) <= 8 else 16
        f.setPointSizeF(max(6, sz * k / 96 * 1.33))
        p.setFont(f)
        y = y0 + 1.9 * k
        width = W - 1.6 * k
        if s.layout == "Картинка и текст" and s.image and Path(s.image).exists():
            width = W / 2 - 1.0 * k
            img = QImage(s.image)
            if not img.isNull():
                tw = W / 2 - 0.9 * k
                th = img.height() * tw / img.width()
                p.drawImage(QRectF(x0 + W / 2 + 0.1 * k, y0 + 1.9 * k, tw, min(th, H - 2.2 * k)), img)
        if s.layout != "Только заголовок":
            for line in lines:
                p.fillRect(QRectF(x0 + 0.8 * k, y + sz * k / 96 * 0.5, sz * k / 96 * 0.45, sz * k / 96 * 0.45), QColor(acc))
                r = p.boundingRect(QRectF(x0 + 0.8 * k + sz * k / 96, y, width - sz * k / 96, H), Qt.TextWordWrap, line)
                p.drawText(r, Qt.TextWordWrap, line)
                y += r.height() + 10 * k / 96


class SlidesEditor(QMainWindow):
    def __init__(self, files: list[str] | None = None, main=None):
        super().__init__()
        self.main = main
        self.path: str | None = None
        self.base: str | None = None
        self.slides: list[SlideData] = [SlideData("Название презентации", "Подзаголовок", layout="Титульный")]
        self.resize(1360, 820)

        self.lst = QListWidget()
        self.lst.setMaximumWidth(260)
        self.lst.currentRowChanged.connect(self.show_slide)
        self.preview = SlidePreview()
        self.title = QLineEdit()
        self.body = QPlainTextEdit()
        self.body.setPlaceholderText("Пункты слайда, каждый с новой строки")
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Заметки докладчика")
        self.notes.setFixedHeight(70)
        self.layout_box = QComboBox()
        self.layout_box.addItems(LAYOUTS)
        self.img = QLineEdit()
        self.img.setPlaceholderText("картинка для слайда (необязательно)")
        ib = QPushButton("…")
        ib.clicked.connect(self.pick_img)
        self.theme_box = QComboBox()
        self.theme_box.addItems(list(THEMES))
        self.theme_box.currentTextChanged.connect(self.on_theme)
        for w in (self.title,):
            w.textChanged.connect(self.pull)
        self.body.textChanged.connect(self.pull)
        self.notes.textChanged.connect(self.pull)
        self.layout_box.currentTextChanged.connect(self.pull)
        self.img.textChanged.connect(self.pull)

        form = QFormLayout()
        form.addRow("Заголовок:", self.title)
        form.addRow("Текст:", self.body)
        form.addRow("Заметки:", self.notes)
        form.addRow("Макет:", self.layout_box)
        ir = QHBoxLayout()
        ir.addWidget(self.img, 1)
        ir.addWidget(ib)
        form.addRow("Картинка:", ir)
        form.addRow("Оформление:", self.theme_box)
        self.base_lbl = QLabel("")
        self.base_lbl.setObjectName("muted")
        self.base_lbl.setWordWrap(True)
        form.addRow("", self.base_lbl)

        mid = QWidget()
        ml = QVBoxLayout(mid)
        ml.addWidget(self.preview, 3)
        ml.addLayout(form, 2)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(self.lst, 1)
        row = QHBoxLayout()
        for t, fn in (("＋", self.add_slide), ("－", self.del_slide), ("▲", lambda: self.move(-1)), ("▼", lambda: self.move(1))):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        ll.addLayout(row)

        self.ai = AIPanel(
            [("Презентация по теме", "Сделай презентацию на 8 слайдов на тему: "),
             ("Улучшить тексты", "Сделай тексты слайдов короче и сильнее"),
             ("Заметки докладчика", "Напиши заметки докладчика ко всем слайдам"),
             ("Добавить вывод", "Добавь в конец слайд с выводами")],
            self._ai_prompt, self._ai_answer,
            "ИИ пишет и переписывает слайды. Для своей темы допиши её в поле и нажми «Сделать».")
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(mid)
        split.addWidget(self.ai)
        split.setSizes([240, 760, 340])
        self.setCentralWidget(split)
        tb = QToolBar()
        self.addToolBar(tb)
        for t, fn in (("📄 Новая", self.new), ("📂 Открыть", self.open_dialog), ("💾 Сохранить", self.save),
                      ("Сохранить как…", self.save_as), ("📕 В PDF", self.to_pdf), ("🖼 В картинки", self.to_images),
                      ("🎬 В видео", self.to_video)):
            a = QAction(t, self)
            a.triggered.connect(fn)
            tb.addAction(a)
        from .. import share
        share.editor_actions(self, tb, self._send_file)
        self.refresh_list()
        if files:
            self.open_file(files[0])
        self.setWindowTitle(f"📽 Презентация — {APP_NAME}")

    # ---- список
    def refresh_list(self, select: int | None = None):
        cur = self.lst.currentRow() if select is None else select
        self.lst.blockSignals(True)
        self.lst.clear()
        for i, s in enumerate(self.slides, 1):
            self.lst.addItem(f"{i}. {s.title or '(без заголовка)'}")
        self.lst.blockSignals(False)
        self.lst.setCurrentRow(max(0, min(cur, len(self.slides) - 1)))
        self.show_slide(self.lst.currentRow())

    def show_slide(self, i):
        if i < 0 or i >= len(self.slides):
            return
        s = self.slides[i]
        self._loading = True
        self.title.setText(s.title)
        self.body.setPlainText(s.body)
        self.notes.setPlainText(s.notes)
        self.layout_box.setCurrentText(s.layout)
        self.img.setText(s.image)
        self._loading = False
        self.preview.slide = s
        self.preview.update()

    def pull(self):
        if getattr(self, "_loading", False):
            return
        i = self.lst.currentRow()
        if i < 0:
            return
        s = self.slides[i]
        s.title, s.body, s.notes = self.title.text(), self.body.toPlainText(), self.notes.toPlainText()
        s.layout, s.image = self.layout_box.currentText(), self.img.text().strip()
        it = self.lst.item(i)
        if it:
            it.setText(f"{i + 1}. {s.title or '(без заголовка)'}")
        self.preview.update()

    def on_theme(self, t):
        self.preview.theme = t
        self.preview.update()

    def pick_img(self):
        p, _ = QFileDialog.getOpenFileName(self, "Картинка", "", "Картинки (*.png *.jpg *.jpeg)")
        if p:
            self.img.setText(p)
            if self.layout_box.currentText() in ("Заголовок и текст",):
                self.layout_box.setCurrentText("Картинка и текст")

    def add_slide(self):
        i = self.lst.currentRow() + 1
        self.slides.insert(i, SlideData("Новый слайд", ""))
        self.refresh_list(i)

    def del_slide(self):
        i = self.lst.currentRow()
        if len(self.slides) > 1 and i >= 0:
            self.slides.pop(i)
            self.refresh_list(i)

    def move(self, d):
        i = self.lst.currentRow()
        j = i + d
        if 0 <= j < len(self.slides):
            self.slides[i], self.slides[j] = self.slides[j], self.slides[i]
            self.refresh_list(j)

    # ---- файлы
    def new(self):
        if self.main:
            self.main.open_tool("slides_editor", [])

    def open_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, "Открыть презентацию", "", "PowerPoint (*.pptx *.ppt *.odp)")
        if p:
            self.open_file(p)

    def open_file(self, p: str):
        try:
            src = p
            if Path(p).suffix.lower() in (".ppt", ".odp"):
                import tempfile
                from ..office_engine import convert_any
                src = str(Path(tempfile.mkdtemp()) / (Path(p).stem + ".pptx"))
                convert_any(p, "pptx", src)
            slides, theme = read_pptx_ex(src)
            self.slides = slides or [SlideData()]
            self.path = p if Path(p).suffix.lower() == ".pptx" else None
            if theme:
                self.base = None
                self.theme_box.setCurrentText(theme)
                self.base_lbl.setText("")
            else:
                self.base = src
                self.base_lbl.setText("Открыт готовый файл: при сохранении его оформление остаётся, меняются только "
                                      "тексты, порядок и новые слайды.")
            push_recent("recent_files", [p])
            self.refresh_list(0)
            self.setWindowTitle(f"📽 {Path(p).name} — {APP_NAME}")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось открыть: {e}")

    def save(self):
        if self.path:
            self.write(self.path)
        else:
            self.save_as()

    def save_as(self):
        p, _ = QFileDialog.getSaveFileName(self, "Сохранить", str(Path.home() / "Documents" / "Презентация.pptx"),
                                           "PowerPoint (*.pptx)")
        if p:
            if not p.lower().endswith(".pptx"):
                p += ".pptx"
            if self.write(p):
                self.path = p

    def write(self, p: str) -> bool:
        try:
            from ..history import snapshot
            snapshot(p, "перед сохранением")
        except Exception:
            pass
        try:
            build_pptx(self.slides, self.theme_box.currentText(), p, self.base)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось сохранить: {e}")
            return False
        push_recent("recent_outputs", [p])
        self.statusBar().showMessage(f"Сохранено: {p}", 5000)
        return True

    def _temp_pptx(self) -> str:
        import tempfile
        p = str(Path(tempfile.mkdtemp()) / "slides.pptx")
        build_pptx(self.slides, self.theme_box.currentText(), p, self.base)
        return p

    def _send_file(self) -> str:
        from .. import share
        stem = Path(self.path or "Презентация").stem or "Презентация"
        out = share.outgoing_path(stem + ".pptx")
        build_pptx(self.slides, self.theme_box.currentText(), str(out), self.base)
        return str(out)

    def to_pdf(self):
        from ..office_engine import to_pdf
        p, _ = QFileDialog.getSaveFileName(self, "PDF", str(Path.home() / "Documents" / "Презентация.pdf"), "PDF (*.pdf)")
        if not p:
            return
        try:
            to_pdf(self._temp_pptx(), p)
            from ..gui import open_path
            open_path(p)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, str(e))

    def to_images(self):
        d = QFileDialog.getExistingDirectory(self, "Куда сохранить картинки слайдов")
        if not d:
            return
        try:
            outs = export_images(self._temp_pptx(), Path(d) / "Слайды", 150)
            from ..gui import open_path
            open_path(str(Path(outs[0]).parent))
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, str(e))

    def to_video(self):
        p, _ = QFileDialog.getSaveFileName(self, "Видео", str(Path.home() / "Videos" / "Презентация.mp4"), "MP4 (*.mp4)")
        if not p:
            return
        from PySide6.QtWidgets import QInputDialog
        sec, ok = QInputDialog.getDouble(self, "Видео", "Секунд на слайд:", 4.0, 1.0, 60.0, 1)
        if not ok:
            return
        try:
            import tempfile
            imgs = export_images(self._temp_pptx(), Path(tempfile.mkdtemp()), 150)
            images_to_video(imgs, p, sec)
            from ..gui import open_path
            open_path(p)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось сделать видео: {e}")

    # ---- ИИ
    def _ai_prompt(self, request):
        cur = [{"title": s.title, "body": s.body, "notes": s.notes, "layout": s.layout} for s in self.slides]
        system = ("Ты ИИ в редакторе презентаций. Верни ТОЛЬКО JSON: {\"slides\":[{\"title\":..., \"body\":\"пункт\\nпункт\", "
                  "\"notes\":..., \"layout\":один из " + json.dumps(LAYOUTS, ensure_ascii=False) + "}], \"say\":\"...\"} — "
                  "полный новый список слайдов. Пункты короткие (до 12 слов), 3–6 на слайд. Первый слайд обычно «Титульный». "
                  "Если это просто вопрос — {\"answer\":\"...\"}. Пиши по-русски, если не просят иначе.")
        user = f"Текущие слайды:\n{json.dumps(cur, ensure_ascii=False)}\n\nПросьба: {request}"
        return system, user

    def _ai_answer(self, ans, request):
        from ..ai import extract_json
        data = extract_json(ans)
        if data.get("answer"):
            return data["answer"]
        new = []
        old = self.slides
        for i, d in enumerate(data.get("slides", [])):
            s = SlideData(d.get("title", ""), d.get("body", ""), d.get("notes", ""),
                          d.get("layout", "Заголовок и текст") if d.get("layout") in LAYOUTS else "Заголовок и текст")
            if i < len(old):
                s.src_index, s.image = old[i].src_index, old[i].image
            new.append(s)
        if new:
            self.slides = new
            self.refresh_list(0)
        return "✔ " + data.get("say", f"Слайдов: {len(new)}")


def open_slides(files, main):
    return SlidesEditor(files, main)
