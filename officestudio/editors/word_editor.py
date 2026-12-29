"""Группа 1: редактор документов (как Word)."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import (
    QAction, QColor, QFont, QImage, QKeySequence, QTextBlockFormat, QTextCharFormat, QTextCursor,
    QTextDocument, QTextDocumentFragment, QTextDocumentWriter, QTextFormat, QTextListFormat, QTextTableFormat,
)
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFontComboBox, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSpinBox, QSplitter,
    QTextEdit, QToolBar, QVBoxLayout, QWidget,
)

from ..ai_panel import AIPanel
from ..core import APP_NAME, UserError, push_recent
from . import docx_io

OPEN_FILTER = ("Документы (*.docx *.doc *.odt *.rtf *.txt *.md *.html *.htm);;Все файлы (*)")


class FindReplace(QDialog):
    def __init__(self, editor: QTextEdit, parent=None):
        super().__init__(parent)
        self.ed = editor
        self.setWindowTitle("Найти и заменить")
        lay = QFormLayout(self)
        self.f = QLineEdit()
        self.r = QLineEdit()
        self.case = QCheckBox("С учётом регистра")
        self.whole = QCheckBox("Слово целиком")
        lay.addRow("Найти:", self.f)
        lay.addRow("Заменить на:", self.r)
        lay.addRow(self.case)
        lay.addRow(self.whole)
        row = QHBoxLayout()
        for t, fn in (("Найти далее", self.find_next), ("Заменить", self.replace_one), ("Заменить все", self.replace_all)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addRow(row)
        self.info = QLabel("")
        lay.addRow(self.info)

    def _flags(self):
        fl = QTextDocument.FindFlag(0)
        if self.case.isChecked():
            fl |= QTextDocument.FindCaseSensitively
        if self.whole.isChecked():
            fl |= QTextDocument.FindWholeWords
        return fl

    def find_next(self) -> bool:
        if not self.f.text():
            return False
        ok = self.ed.find(self.f.text(), self._flags())
        if not ok:
            c = self.ed.textCursor()
            c.movePosition(QTextCursor.Start)
            self.ed.setTextCursor(c)
            ok = self.ed.find(self.f.text(), self._flags())
        self.info.setText("" if ok else "Не найдено")
        return ok

    def replace_one(self):
        c = self.ed.textCursor()
        if c.hasSelection() and (c.selectedText() == self.f.text() or
                                 (not self.case.isChecked() and c.selectedText().lower() == self.f.text().lower())):
            c.insertText(self.r.text())
        self.find_next()

    def replace_all(self):
        if not self.f.text():
            return
        doc = self.ed.document()
        c = QTextCursor(doc)
        c.beginEditBlock()
        n = 0
        cur = doc.find(self.f.text(), 0, self._flags())
        while not cur.isNull():
            cur.insertText(self.r.text())
            n += 1
            cur = doc.find(self.f.text(), cur.position(), self._flags())
        c.endEditBlock()
        self.info.setText(f"Заменено: {n}")


class WordEditor(QMainWindow):
    def __init__(self, files: list[str] | None = None, main=None):
        super().__init__()
        self.main = main
        self.path: str | None = None
        self.header_text = ""
        self.footer_text = ""
        self.page_numbers = False
        self.tmp = docx_io.new_temp_dir()
        self.resize(1280, 860)

        self.ed = QTextEdit()
        self.ed.setAcceptRichText(True)
        self.ed.document().setDocumentMargin(48)
        f = QFont("Times New Roman", 12)
        self.ed.document().setDefaultFont(f)
        self.ed.setStyleSheet("QTextEdit { background: #ffffff; color: #111; border-radius: 6px; }")
        self.ed.cursorPositionChanged.connect(self.sync_toolbar)
        self.ed.textChanged.connect(self.update_status)
        self.ed.document().modificationChanged.connect(lambda m: self.update_title())

        self.ai = AIPanel(
            [("Исправить ошибки", "Исправь орфографию и пунктуацию"),
             ("Улучшить стиль", "Сделай текст понятнее и живее, смысл не меняй"),
             ("Сократить", "Сократи текст примерно вдвое"),
             ("Продолжить", "Продолжи текст с того места, где стоит курсор"),
             ("Официальнее", "Перепиши в деловом стиле"),
             ("На английский", "Переведи на английский"),
             ("Пересказ", "Сделай краткий пересказ главного списком"),
             ("Оглавление и заголовки", "Расставь заголовки разделов, текст не меняй")],
            self._ai_prompt, self._ai_answer,
            "Работает с выделенным текстом, а если ничего не выделено — со всем документом. "
            "Можно попросить написать документ с нуля. Отменить правку ИИ — Ctrl+Z.")
        self.ai.add_result_button("Вставить в курсор", lambda t: self.insert_markdown(t))
        self.ai.add_result_button("Копировать", lambda t: __import__("PySide6.QtWidgets").QtWidgets.QApplication.clipboard().setText(t))

        split = QSplitter()
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(40, 10, 40, 10)
        wl.addWidget(self.ed)
        split.addWidget(wrap)
        split.addWidget(self.ai)
        split.setSizes([900, 340])
        self.setCentralWidget(split)
        self.build_toolbars()
        self.status = QLabel()
        self.statusBar().addWidget(self.status)
        self.update_status()
        self.update_title()
        if files:
            self.open_file(files[0])

    # ------------------------------------------------------------ панели
    def _act(self, tb: QToolBar, text: str, fn, shortcut: str | None = None, tip: str = "", checkable=False):
        a = QAction(text, self)
        a.triggered.connect(fn)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setToolTip(tip or text)
        a.setCheckable(checkable)
        tb.addAction(a)
        return a

    def build_toolbars(self):
        t1 = QToolBar("Файл")
        t1.setIconSize(QSize(16, 16))
        self.addToolBar(t1)
        self._act(t1, "📄 Новый", self.new_doc, "Ctrl+N")
        self._act(t1, "📂 Открыть", self.open_dialog, "Ctrl+O")
        self._act(t1, "💾 Сохранить", self.save, "Ctrl+S")
        self._act(t1, "Сохранить как…", self.save_as, "Ctrl+Shift+S")
        self._act(t1, "📕 В PDF", self.export_pdf)
        self._act(t1, "🖨 Печать", self.print_doc, "Ctrl+P")
        from .. import share
        share.editor_actions(self, t1, self._send_file, print_fn=False)
        t1.addSeparator()
        self._act(t1, "↶", self.ed.undo, "Ctrl+Z", "Отменить")
        self._act(t1, "↷", self.ed.redo, "Ctrl+Y", "Повторить")
        self._act(t1, "🔎 Найти и заменить", self.find_replace, "Ctrl+H")
        t1.addSeparator()
        self._act(t1, "▦ Таблица", self.insert_table)
        self._act(t1, "🖼 Картинка", self.insert_image)
        self._act(t1, "⤓ Разрыв страницы", self.page_break, "Ctrl+Return")
        self._act(t1, "≡ Оглавление", self.insert_toc)
        self._act(t1, "▭ Колонтитулы", self.headers_dialog)

        self.addToolBarBreak()
        t2 = QToolBar("Формат")
        self.addToolBar(t2)
        self.style_box = QComboBox()
        self.style_box.addItems(["Обычный", "Заголовок 1", "Заголовок 2", "Заголовок 3", "Цитата"])
        self.style_box.activated.connect(self.apply_style)
        t2.addWidget(self.style_box)
        self.font_box = QFontComboBox()
        self.font_box.setCurrentFont(QFont("Times New Roman"))
        self.font_box.currentFontChanged.connect(lambda f: self.merge_fmt(family=f.family()))
        t2.addWidget(self.font_box)
        self.size_box = QComboBox()
        self.size_box.setEditable(True)
        self.size_box.addItems([str(s) for s in (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48, 72)])
        self.size_box.setCurrentText("12")
        self.size_box.textActivated.connect(lambda s: s.replace(",", ".").replace(".", "", 1).isdigit()
                                            and self.merge_fmt(size=float(s.replace(",", "."))))
        t2.addWidget(self.size_box)
        self.a_bold = self._act(t2, "Ж", lambda c: self.merge_fmt(bold=c), "Ctrl+B", "Жирный", True)
        self.a_italic = self._act(t2, "К", lambda c: self.merge_fmt(italic=c), "Ctrl+I", "Курсив", True)
        self.a_under = self._act(t2, "Ч", lambda c: self.merge_fmt(underline=c), "Ctrl+U", "Подчёркнутый", True)
        self.a_strike = self._act(t2, "З̶", lambda c: self.merge_fmt(strike=c), None, "Зачёркнутый", True)
        self._act(t2, "x²", lambda: self.merge_fmt(valign=QTextCharFormat.AlignSuperScript), None, "Верхний индекс")
        self._act(t2, "x₂", lambda: self.merge_fmt(valign=QTextCharFormat.AlignSubScript), None, "Нижний индекс")
        self._act(t2, "🎨 Цвет", self.pick_color)
        self._act(t2, "🖍 Маркер", self.pick_highlight)
        self._act(t2, "⌫ Сбросить формат", self.clear_format)
        t2.addSeparator()
        self._act(t2, "⯇", lambda: self.align(Qt.AlignLeft), "Ctrl+L", "По левому краю")
        self._act(t2, "≡", lambda: self.align(Qt.AlignHCenter), "Ctrl+E", "По центру")
        self._act(t2, "⯈", lambda: self.align(Qt.AlignRight), "Ctrl+R", "По правому краю")
        self._act(t2, "☰", lambda: self.align(Qt.AlignJustify), "Ctrl+J", "По ширине")
        t2.addSeparator()
        self._act(t2, "• Список", lambda: self.make_list(QTextListFormat.ListDisc))
        self._act(t2, "1. Список", lambda: self.make_list(QTextListFormat.ListDecimal))
        self._act(t2, "→", lambda: self.indent(1), None, "Увеличить отступ")
        self._act(t2, "←", lambda: self.indent(-1), None, "Уменьшить отступ")
        self.spacing = QComboBox()
        self.spacing.addItems(["Интервал 1.0", "Интервал 1.15", "Интервал 1.5", "Интервал 2.0"])
        self.spacing.activated.connect(self.set_spacing)
        t2.addWidget(self.spacing)

    # ------------------------------------------------------------ форматирование
    def merge_fmt(self, family=None, size=None, bold=None, italic=None, underline=None, strike=None, valign=None):
        fmt = QTextCharFormat()
        if family:
            fmt.setFontFamilies([family])
        if size:
            fmt.setFontPointSize(size)
        if bold is not None:
            fmt.setFontWeight(QFont.Bold if bold else QFont.Normal)
        if italic is not None:
            fmt.setFontItalic(italic)
        if underline is not None:
            fmt.setFontUnderline(underline)
        if strike is not None:
            fmt.setFontStrikeOut(strike)
        if valign is not None:
            cur = self.ed.currentCharFormat().verticalAlignment()
            fmt.setVerticalAlignment(QTextCharFormat.AlignNormal if cur == valign else valign)
        c = self.ed.textCursor()
        if not c.hasSelection():
            c.select(QTextCursor.WordUnderCursor)
        c.mergeCharFormat(fmt)
        self.ed.mergeCurrentCharFormat(fmt)
        self.ed.setFocus()

    def pick_color(self):
        col = QColorDialog.getColor(Qt.red, self, "Цвет текста")
        if col.isValid():
            fmt = QTextCharFormat()
            fmt.setForeground(col)
            self.ed.mergeCurrentCharFormat(fmt)

    def pick_highlight(self):
        col = QColorDialog.getColor(QColor("#fff176"), self, "Цвет маркера")
        if col.isValid():
            fmt = QTextCharFormat()
            fmt.setBackground(col)
            self.ed.mergeCurrentCharFormat(fmt)

    def clear_format(self):
        c = self.ed.textCursor()
        fmt = QTextCharFormat()
        fmt.setFont(self.ed.document().defaultFont())
        c.setCharFormat(fmt)

    def align(self, a):
        self.ed.setAlignment(a)

    def make_list(self, style):
        c = self.ed.textCursor()
        if c.currentList() and c.currentList().format().style() == style:
            bf = QTextBlockFormat()
            bf.setIndent(0)
            lst = c.currentList()
            for i in range(lst.count() - 1, -1, -1):
                lst.remove(lst.item(i))
            c.setBlockFormat(bf)
            return
        lf = QTextListFormat()
        lf.setStyle(style)
        lf.setIndent(max(1, c.blockFormat().indent() + 1))
        c.createList(lf)

    def indent(self, d: int):
        c = self.ed.textCursor()
        lst = c.currentList()
        if lst:
            lf = lst.format()
            lf.setIndent(max(1, lf.indent() + d))
            lst.setFormat(lf)
        else:
            bf = c.blockFormat()
            bf.setIndent(max(0, bf.indent() + d))
            c.setBlockFormat(bf)

    def set_spacing(self, idx: int):
        val = [100, 115, 150, 200][idx]
        c = self.ed.textCursor()
        bf = c.blockFormat()
        bf.setLineHeight(val, 1)  # ProportionalHeight
        c.mergeBlockFormat(bf)

    def apply_style(self, idx: int):
        c = self.ed.textCursor()
        c.beginEditBlock()
        bf = c.blockFormat()
        cf = QTextCharFormat()
        level = {1: 1, 2: 2, 3: 3}.get(idx, 0)
        bf.setHeadingLevel(level)
        if level:
            cf.setFontWeight(QFont.Bold)
            cf.setFontPointSize({1: 20, 2: 16, 3: 14}[level])
            bf.setTopMargin(12)
            bf.setBottomMargin(6)
        else:
            cf.setFontWeight(QFont.Normal)
            cf.setFontPointSize(self.ed.document().defaultFont().pointSizeF())
        if idx == 4:
            bf.setLeftMargin(30)
            cf.setFontItalic(True)
        else:
            bf.setLeftMargin(0)
            cf.setFontItalic(False)
        c.setBlockFormat(bf)
        c.select(QTextCursor.BlockUnderCursor)
        c.mergeCharFormat(cf)
        c.endEditBlock()

    def sync_toolbar(self):
        cf = self.ed.currentCharFormat()
        self.a_bold.setChecked(cf.fontWeight() >= 600)
        self.a_italic.setChecked(cf.fontItalic())
        self.a_under.setChecked(cf.fontUnderline())
        self.a_strike.setChecked(cf.fontStrikeOut())
        if cf.fontPointSize() > 0:
            self.size_box.setCurrentText(f"{cf.fontPointSize():g}")
        fams = cf.fontFamilies()
        if fams:
            self.font_box.blockSignals(True)
            self.font_box.setCurrentFont(QFont(fams[0] if isinstance(fams, (list, tuple)) else str(fams)))
            self.font_box.blockSignals(False)
        hl = self.ed.textCursor().blockFormat().headingLevel()
        self.style_box.setCurrentIndex(hl if 0 < hl <= 3 else 0)

    # ------------------------------------------------------------ вставки
    def insert_table(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Таблица")
        lay = QFormLayout(dlg)
        r, c = QSpinBox(), QSpinBox()
        r.setRange(1, 200), c.setRange(1, 30)
        r.setValue(3), c.setValue(3)
        hdr = QCheckBox("Первая строка — заголовок (жирная)")
        hdr.setChecked(True)
        lay.addRow("Строк:", r)
        lay.addRow("Столбцов:", c)
        lay.addRow(hdr)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        tf = QTextTableFormat()
        tf.setBorder(1)
        tf.setCellPadding(4)
        tf.setCellSpacing(0)
        tf.setBorderCollapse(True)
        tf.setWidth(__import__("PySide6.QtGui").QtGui.QTextLength(__import__("PySide6.QtGui").QtGui.QTextLength.PercentageLength, 100))
        t = self.ed.textCursor().insertTable(r.value(), c.value(), tf)
        if hdr.isChecked():
            for col in range(c.value()):
                cf = QTextCharFormat()
                cf.setFontWeight(QFont.Bold)
                t.cellAt(0, col).firstCursorPosition().setCharFormat(cf)

    def insert_image(self):
        p, _ = QFileDialog.getOpenFileName(self, "Картинка", "", "Картинки (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if not p:
            return
        img = QImage(p)
        if img.isNull():
            QMessageBox.warning(self, APP_NAME, "Не получилось открыть картинку.")
            return
        url = QUrl.fromLocalFile(p).toString()
        self.ed.document().addResource(QTextDocument.ImageResource, QUrl(url), img)
        from PySide6.QtGui import QTextImageFormat
        fmt = QTextImageFormat()
        fmt.setName(url)
        w = min(img.width(), 600)
        fmt.setWidth(w)
        fmt.setHeight(img.height() * w / max(img.width(), 1))
        self.ed.textCursor().insertImage(fmt)

    def page_break(self):
        c = self.ed.textCursor()
        c.insertBlock()
        bf = c.blockFormat()
        bf.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
        c.setBlockFormat(bf)

    def insert_toc(self):
        doc = self.ed.document()
        heads = []
        b = doc.begin()
        while b.isValid():
            lvl = b.blockFormat().headingLevel()
            if lvl and b.text().strip():
                heads.append((lvl, b.text().strip()))
            b = b.next()
        if not heads:
            QMessageBox.information(self, APP_NAME, "В документе нет заголовков. Сделай их через список стилей "
                                                    "(«Заголовок 1/2/3») или попроси ИИ расставить заголовки.")
            return
        html = "<h2>Оглавление</h2>" + "".join(
            f"<p style='margin-left:{(l - 1) * 24}px'>{t}</p>" for l, t in heads)
        self.ed.textCursor().insertHtml(html)

    def headers_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Колонтитулы")
        lay = QFormLayout(dlg)
        h, f = QLineEdit(self.header_text), QLineEdit(self.footer_text)
        pn = QCheckBox("Номера страниц внизу")
        pn.setChecked(self.page_numbers)
        lay.addRow("Верхний колонтитул:", h)
        lay.addRow("Нижний колонтитул:", f)
        lay.addRow(pn)
        lay.addRow(QLabel("Колонтитулы видны в Word и в PDF после сохранения."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec() == QDialog.Accepted:
            self.header_text, self.footer_text, self.page_numbers = h.text(), f.text(), pn.isChecked()
            self.ed.document().setModified(True)

    def find_replace(self):
        dlg = FindReplace(self.ed, self)
        c = self.ed.textCursor()
        if c.hasSelection():
            dlg.f.setText(c.selectedText())
        dlg.show()

    # ------------------------------------------------------------ файлы
    def update_title(self):
        name = Path(self.path).name if self.path else "Новый документ"
        mod = " •" if self.ed.document().isModified() else ""
        self.setWindowTitle(f"📝 {name}{mod} — {APP_NAME}")

    def update_status(self):
        text = self.ed.toPlainText()
        words = len(re.findall(r"\w+", text))
        nospace = len(re.sub(r"\s", "", text))
        self.status.setText(f"Слов: {words}   Символов: {len(text)}   Без пробелов: {nospace}"
                            f"   Страниц ≈ {max(1, round(len(text) / 1800 + 0.4))}")

    def confirm_discard(self) -> bool:
        if not self.ed.document().isModified():
            return True
        r = QMessageBox.question(self, APP_NAME, "Сохранить изменения?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        if self.confirm_discard():
            e.accept()
        else:
            e.ignore()

    def new_doc(self):
        if self.main:
            self.main.open_tool("word_editor", [])
        else:
            WordEditor().show()

    def open_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, "Открыть документ", "", OPEN_FILTER)
        if p:
            if self.ed.document().isEmpty() and not self.path:
                self.open_file(p)
            elif self.main:
                self.main.open_tool("word_editor", [p])

    def open_file(self, path: str):
        ext = Path(path).suffix.lower()
        try:
            src = path
            if ext in (".doc", ".odt", ".rtf"):
                from ..office_engine import convert_any
                src = str(self.tmp / (Path(path).stem + ".docx"))
                convert_any(path, "docx", src)
                ext = ".docx"
            if ext in (".docx", ".docm"):
                html, warns = docx_io.docx_to_html(src, self.tmp)
                self.ed.setHtml(html)
                self.header_text, self.footer_text = docx_io.read_header_footer(src)
            elif ext == ".md":
                from ..textio import read_text_file
                self.ed.setMarkdown(read_text_file(path))
            elif ext in (".html", ".htm"):
                from ..textio import read_text_file
                self.ed.setHtml(read_text_file(path))
            else:
                from ..textio import read_text_file
                self.ed.setPlainText(read_text_file(path))
        except UserError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось открыть файл: {e}")
            return
        self.path = path if ext in (".docx", ".txt", ".md", ".html", ".htm") and Path(path).suffix.lower() == ext else None
        self.opened_from = path
        self.ed.document().setModified(False)
        push_recent("recent_files", [path])
        self.update_title()

    def save(self) -> bool:
        if not self.path:
            return self.save_as()
        return self.write(self.path)

    def save_as(self) -> bool:
        start = self.path or (str(Path(getattr(self, "opened_from", "")).with_suffix(".docx"))
                              if getattr(self, "opened_from", None) else str(Path.home() / "Documents" / "Документ.docx"))
        p, flt = QFileDialog.getSaveFileName(self, "Сохранить как", start,
                                             "Word (*.docx);;PDF (*.pdf);;OpenDocument (*.odt);;Веб-страница (*.html);;"
                                             "Markdown (*.md);;Текст (*.txt)")
        if not p:
            return False
        if not Path(p).suffix:
            p += {"Word": ".docx", "PDF": ".pdf", "OpenDocument": ".odt"}.get(flt.split(" ")[0], ".docx")
        if Path(p).suffix.lower() == ".pdf":
            return self.export_pdf(p)
        ok = self.write(p)
        if ok:
            self.path = p
            self.update_title()
        return ok

    def write(self, p: str) -> bool:
        try:
            from ..history import snapshot
            snapshot(p, "перед сохранением")
        except Exception:
            pass
        ext = Path(p).suffix.lower()
        try:
            doc = self.ed.document()
            if ext == ".docx":
                docx_io.save_docx(doc, p, self.header_text, self.footer_text, self.page_numbers,
                                  doc.defaultFont().family(), doc.defaultFont().pointSizeF())
            elif ext == ".odt":
                w = QTextDocumentWriter(p, b"ODF")
                if not w.write(doc):
                    raise UserError("Не получилось записать ODT")
            elif ext in (".html", ".htm"):
                Path(p).write_text(doc.toHtml(), "utf-8")
            elif ext == ".md":
                Path(p).write_text(doc.toMarkdown(), "utf-8")
            else:
                Path(p).write_text(doc.toPlainText(), "utf-8")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось сохранить: {e}")
            return False
        doc.setModified(False)
        push_recent("recent_outputs", [p])
        self.statusBar().showMessage(f"Сохранено: {p}", 5000)
        if self.main:
            self.main.refresh_recent()
        return True

    def export_pdf(self, target: str | None = None) -> bool:
        if not target:
            base = Path(self.path or getattr(self, "opened_from", "") or Path.home() / "Documents" / "Документ")
            target, _ = QFileDialog.getSaveFileName(self, "Сохранить PDF", str(base.with_suffix(".pdf")), "PDF (*.pdf)")
            if not target:
                return False
        from ..office_engine import find_soffice, has_ms_office, to_pdf
        try:
            if has_ms_office() or find_soffice():
                tmp = self.tmp / "export.docx"
                docx_io.save_docx(self.ed.document(), str(tmp), self.header_text, self.footer_text, self.page_numbers,
                                  self.ed.document().defaultFont().family(),
                                  self.ed.document().defaultFont().pointSizeF())
                to_pdf(tmp, target)
            else:
                from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter
                from PySide6.QtCore import QMarginsF
                w = QPdfWriter(target)
                w.setPageSize(QPageSize(QPageSize.A4))
                w.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)
                d = self.ed.document().clone()
                d.setDocumentMargin(0)
                d.print_(w)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось сделать PDF: {e}")
            return False
        push_recent("recent_outputs", [target])
        self.statusBar().showMessage(f"PDF готов: {target}", 6000)
        from ..gui import open_path
        open_path(target)
        return True

    def print_doc(self):
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        pr = QPrinter(QPrinter.HighResolution)
        pr.setDocName(Path(self.path).name if self.path else "Документ")
        dlg = QPrintDialog(pr, self)
        dlg.setWindowTitle("Печать — выбери принтер")
        if dlg.exec() == QDialog.Accepted:
            self.ed.document().print_(pr)

    def _send_file(self) -> str:
        """Файл для отправки: сохранённый документ или свежая копия текущего текста."""
        if self.path and not self.ed.document().isModified() and Path(self.path).exists():
            return self.path
        from .. import share
        stem = Path(self.path or getattr(self, "opened_from", "") or "Документ").stem or "Документ"
        out = share.outgoing_path(stem + ".docx")
        docx_io.save_docx(self.ed.document(), str(out), self.header_text, self.footer_text, self.page_numbers,
                          self.ed.document().defaultFont().family(), self.ed.document().defaultFont().pointSizeF())
        return str(out)

    # ------------------------------------------------------------ ИИ
    def _ai_prompt(self, request: str) -> tuple[str, str]:
        c = self.ed.textCursor()
        sel = c.selection().toMarkdown().strip() if c.hasSelection() else ""
        whole = self.ed.document().toMarkdown()
        if len(whole) > 60000:
            whole = whole[:60000] + "\n…"
        system = (
            "Ты ИИ внутри текстового редактора (как Word). Пользователь пишет просьбу. Ответь строго так:\n"
            "первая строка — режим: MODE: replace_selection | replace_all | insert | answer\n"
            "дальше — результат в Markdown (заголовки #, списки -, таблицы |, **жирный**).\n"
            "replace_selection — если есть выделенный текст и просьба про него; replace_all — переписать весь документ;\n"
            "insert — добавить новый текст в место курсора (продолжить, написать с нуля, добавить раздел);\n"
            "answer — если это вопрос и документ менять не нужно. Пиши по-русски, если не просят иначе. Без вступлений.")
        cur_ctx = ""
        if not sel:
            pos = c.position()
            plain = self.ed.toPlainText()
            cur_ctx = f"\n\nТекст перед курсором (последние 600 символов):\n{plain[max(0, pos - 600):pos]}"
        user = (f"Просьба: {request}\n\n"
                + (f"Выделенный текст:\n{sel}\n\n" if sel else "Выделения нет.\n\n")
                + f"Весь документ:\n{whole or '(документ пустой)'}{cur_ctx}")
        return system, user

    def _ai_answer(self, ans: str, request: str) -> str:
        m = re.match(r"\s*MODE:\s*(\w+)\s*\n?", ans)
        mode = m.group(1) if m else "insert"
        body = ans[m.end():] if m else ans
        body = body.strip()
        self.ai.last_answer = body
        c = self.ed.textCursor()
        if mode == "answer":
            return body
        if mode == "replace_selection" and c.hasSelection():
            c.insertFragment(QTextDocumentFragment.fromMarkdown(body))
            return "✔ Заменил выделенное. Отменить — Ctrl+Z.\n\n" + body
        if mode == "replace_all":
            c.select(QTextCursor.Document)
            c.insertFragment(QTextDocumentFragment.fromMarkdown(body))
            return "✔ Переписал документ. Отменить — Ctrl+Z.\n\n" + body
        self.insert_markdown(body)
        return "✔ Вставил в документ. Отменить — Ctrl+Z.\n\n" + body

    def insert_markdown(self, md: str):
        c = self.ed.textCursor()
        c.insertFragment(QTextDocumentFragment.fromMarkdown(md))
        self.ed.setTextCursor(c)


def open_word(files, main):
    w = WordEditor(files, main)
    return w
