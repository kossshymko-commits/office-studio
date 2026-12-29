"""Группа 2: редактор таблиц (как Excel)."""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QBrush, QColor, QFont, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSplitter, QTabBar,
    QTableView, QToolBar, QVBoxLayout, QWidget,
)

from ..ai_panel import AIPanel
from ..core import APP_NAME, UserError, push_recent
from .formula import Evaluator, cell_name, col_to_idx, idx_to_col, parse_ref, shift_formula

TOTAL_WORDS = {"итого", "всего", "итого:", "всего:", "total", "сумма"}
NUM_FORMATS = ["Общий", "Число 0", "Число 0,00", "Процент", "Деньги ₽", "Деньги $", "Текст"]
XL_FMT = {"Число 0": "0", "Число 0,00": "0.00", "Процент": "0%", "Деньги ₽": '#,##0.00" ₽"',
          "Деньги $": '"$"#,##0.00', "Текст": "@"}


@dataclass
class Sheet:
    name: str
    cells: dict = field(default_factory=dict)     # (r, c) -> сырое значение (число, текст или "=формула")
    styles: dict = field(default_factory=dict)    # (r, c) -> {"bold":, "bg":, "fg":, "fmt":, "align":}
    widths: dict = field(default_factory=dict)    # c -> px
    charts: list = field(default_factory=list)    # {"type":, "range":, "title":}

    def used(self) -> tuple[int, int]:
        if not self.cells:
            return 0, 0
        return max(r for r, _ in self.cells) + 1, max(c for _, c in self.cells) + 1


class Book:
    def __init__(self):
        self.sheets: list[Sheet] = [Sheet("Лист1")]
        self._cache: dict = {}
        self._busy: set = set()

    def sheet(self, name: str | None) -> Sheet | None:
        for s in self.sheets:
            if s.name == name:
                return s
        return None

    def invalidate(self):
        self._cache.clear()

    def value(self, sheet: str, r: int, c: int) -> Any:
        key = (sheet, r, c)
        if key in self._cache:
            return self._cache[key]
        sh = self.sheet(sheet)
        if sh is None:
            return "#ССЫЛКА!"
        raw = sh.cells.get((r, c))
        if isinstance(raw, str) and raw.startswith("=") and len(raw) > 1:
            if key in self._busy:
                return "#ЦИКЛ!"
            self._busy.add(key)
            try:
                v = Evaluator(lambda s, rr, cc: self.value(s or sheet, rr, cc), sheet).evaluate(raw)
            finally:
                self._busy.discard(key)
        else:
            v = raw
        self._cache[key] = v
        return v


def parse_input(text: str) -> Any:
    t = text.strip()
    if t == "":
        return None
    if t.startswith("="):
        return t
    s = t.replace("\u00a0", "").replace(" ", "")
    if re.fullmatch(r"-?\d+", s):
        try:
            return int(s)
        except ValueError:
            pass
    if re.fullmatch(r"-?\d+[.,]\d+", s):
        return float(s.replace(",", "."))
    if re.fullmatch(r"-?\d+(?:[.,]\d+)?%", s):
        return float(s[:-1].replace(",", ".")) / 100
    return text


def fmt_value(v: Any, fmt: str | None) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "ИСТИНА" if v else "ЛОЖЬ"
    if isinstance(v, (int, float)):
        f = fmt or "Общий"
        if f == "Процент":
            return f"{v * 100:.0f}%" if float(v * 100).is_integer() else f"{v * 100:.2f}%".replace(".", ",")
        if f.startswith("Деньги"):
            s = f"{v:,.2f}".replace(",", " ").replace(".", ",")
            return s + " ₽" if "₽" in f else "$" + s
        if f == "Число 0":
            return f"{v:,.0f}".replace(",", " ")
        if f == "Число 0,00":
            return f"{v:,.2f}".replace(",", " ").replace(".", ",")
        if isinstance(v, float):
            if v.is_integer() and abs(v) < 1e15:
                return str(int(v))
            return f"{v:.10g}".replace(".", ",")
        return str(v)
    return str(v)


class SheetModel(QAbstractTableModel):
    def __init__(self, book: Book, sheet: Sheet, editor: "SheetEditor"):
        super().__init__()
        self.book, self.sh, self.editor = book, sheet, editor

    def rowCount(self, parent=QModelIndex()):
        return max(self.sh.used()[0] + 60, 200)

    def columnCount(self, parent=QModelIndex()):
        return max(self.sh.used()[1] + 8, 26)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return idx_to_col(section) if orientation == Qt.Horizontal else str(section + 1)
        return None

    def data(self, idx, role=Qt.DisplayRole):
        r, c = idx.row(), idx.column()
        st = self.sh.styles.get((r, c), {})
        if role == Qt.DisplayRole:
            return fmt_value(self.book.value(self.sh.name, r, c), st.get("fmt"))
        if role == Qt.EditRole:
            raw = self.sh.cells.get((r, c))
            return "" if raw is None else (raw if isinstance(raw, str) else fmt_value(raw, None))
        if role == Qt.FontRole and (st.get("bold") or st.get("italic")):
            f = QFont()
            f.setBold(bool(st.get("bold")))
            f.setItalic(bool(st.get("italic")))
            return f
        if role == Qt.BackgroundRole and st.get("bg"):
            return QBrush(QColor(st["bg"]))
        if role == Qt.ForegroundRole:
            if st.get("fg"):
                return QBrush(QColor(st["fg"]))
            v = self.book.value(self.sh.name, r, c)
            if isinstance(v, str) and v.startswith("#"):
                return QBrush(QColor("#d32f2f"))
            return QBrush(QColor("#111"))
        if role == Qt.TextAlignmentRole:
            a = st.get("align")
            if a == "center":
                return int(Qt.AlignCenter)
            if a == "right":
                return int(Qt.AlignRight | Qt.AlignVCenter)
            if a == "left":
                return int(Qt.AlignLeft | Qt.AlignVCenter)
            v = self.book.value(self.sh.name, r, c)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return int(Qt.AlignRight | Qt.AlignVCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None

    def flags(self, idx):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable

    def setData(self, idx, value, role=Qt.EditRole):
        if role != Qt.EditRole:
            return False
        self.editor.set_cells(self.sh, {(idx.row(), idx.column()): parse_input(str(value))})
        return True

    def refresh(self):
        self.beginResetModel()
        self.endResetModel()


class ChartView(QWidget):
    """Простой предпросмотр диаграммы: столбцы, линия, круг."""
    COLORS = ["#4f7cff", "#3ccf91", "#ff9f43", "#ee5a6f", "#a66cff", "#20c5d4", "#ffd43b", "#8d99ae"]

    def __init__(self, kind: str, labels: list[str], series: list[tuple[str, list[float]]], title: str):
        super().__init__()
        self.kind, self.labels, self.series, self.title = kind, labels, series, title
        self.setMinimumSize(640, 420)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        W, H = self.width(), self.height()
        p.setPen(QColor("#222"))
        f = p.font()
        f.setPointSize(12)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 6, W, 26), Qt.AlignCenter, self.title)
        f.setPointSize(9)
        f.setBold(False)
        p.setFont(f)
        if not self.series or not self.labels:
            return
        if self.kind == "Круговая":
            vals = [max(0.0, v) for v in self.series[0][1]]
            tot = sum(vals) or 1
            rect = QRectF(40, 50, min(W - 260, H - 80), min(W - 260, H - 80))
            ang = 90 * 16
            for i, v in enumerate(vals):
                span = -int(v / tot * 360 * 16)
                p.setBrush(QColor(self.COLORS[i % len(self.COLORS)]))
                p.setPen(QPen(QColor("white"), 1))
                p.drawPie(rect, ang, span)
                ang += span
                p.setPen(QColor("#222"))
                p.fillRect(QRectF(rect.right() + 30, 60 + i * 22, 14, 14), QColor(self.COLORS[i % len(self.COLORS)]))
                p.drawText(QPointF(rect.right() + 50, 72 + i * 22), f"{self.labels[i]} — {v:g} ({v / tot * 100:.0f}%)")
            return
        left, top, right, bottom = 70, 46, W - 20, H - 60
        allv = [v for _, vs in self.series for v in vs] + [0]
        lo, hi = min(allv), max(allv)
        if hi == lo:
            hi = lo + 1
        def y(v):
            return bottom - (v - lo) / (hi - lo) * (bottom - top)
        p.setPen(QColor("#ccc"))
        for k in range(6):
            val = lo + (hi - lo) * k / 5
            yy = y(val)
            p.drawLine(QPointF(left, yy), QPointF(right, yy))
            p.setPen(QColor("#555"))
            p.drawText(QRectF(0, yy - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{val:g}")
            p.setPen(QColor("#ccc"))
        n = len(self.labels)
        slot = (right - left) / max(n, 1)
        ns = len(self.series)
        for si, (name, vals) in enumerate(self.series):
            col = QColor(self.COLORS[si % len(self.COLORS)])
            if self.kind == "Столбцы":
                bw = slot * 0.7 / ns
                for i, v in enumerate(vals[:n]):
                    x = left + i * slot + slot * 0.15 + si * bw
                    p.fillRect(QRectF(x, min(y(v), y(0)), bw - 2, abs(y(v) - y(max(lo, 0)))), col)
            else:
                p.setPen(QPen(col, 2.5))
                pts = [QPointF(left + i * slot + slot / 2, y(v)) for i, v in enumerate(vals[:n])]
                for a, b in zip(pts, pts[1:]):
                    p.drawLine(a, b)
                p.setBrush(col)
                for pt in pts:
                    p.drawEllipse(pt, 3.5, 3.5)
            p.setPen(QColor("#222"))
            p.fillRect(QRectF(left + si * 140, H - 22, 12, 12), col)
            p.drawText(QPointF(left + si * 140 + 18, H - 12), name[:18])
        p.setPen(QColor("#333"))
        step = max(1, n // 12)
        for i in range(0, n, step):
            p.drawText(QRectF(left + i * slot, bottom + 4, slot * step, 18), Qt.AlignHCenter, str(self.labels[i])[:14])


class SheetEditor(QMainWindow):
    def __init__(self, files: list[str] | None = None, main=None):
        super().__init__()
        self.main = main
        self.path: str | None = None
        self.book = Book()
        self.undo_stack: list[list] = []
        self.redo_stack: list[list] = []
        self.modified = False
        self.resize(1360, 860)

        self.view = QTableView()
        self.view.setStyleSheet("QTableView { background: white; color: #111; gridline-color: #d9dde5; "
                                "selection-background-color: #cfe0ff; selection-color: #111; }"
                                "QHeaderView::section { background: #eef0f5; color: #333; border: 0; "
                                "border-right: 1px solid #d9dde5; border-bottom: 1px solid #d9dde5; padding: 2px 6px; }")
        self.view.horizontalHeader().setDefaultSectionSize(100)
        self.view.verticalHeader().setDefaultSectionSize(24)
        self.view.horizontalHeader().sectionResized.connect(self._col_resized)

        self.cell_lbl = QLabel("A1")
        self.cell_lbl.setMinimumWidth(60)
        self.fbar = QLineEdit()
        self.fbar.setPlaceholderText("значение или формула, например =СУММ(A1:A10)")
        self.fbar.returnPressed.connect(self.commit_fbar)

        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.currentChanged.connect(self.switch_sheet)
        self.tabs.tabBarDoubleClicked.connect(self.rename_sheet)
        add_tab = QPushButton("+ Лист")
        add_tab.clicked.connect(lambda: self.add_sheet())

        self.ai = AIPanel(
            [("Итоги по столбцам", "Добавь строку Итого с суммами числовых столбцов"),
             ("Формула для столбца", "Добавь столбец с нужной формулой (опиши, какой)"),
             ("Найди ошибки", "Проверь таблицу: пустые места, выбросы, дубли, ошибки в формулах"),
             ("Сводка", "Сделай сводную таблицу по главному текстовому столбцу"),
             ("Диаграмма", "Построй подходящую диаграмму"),
             ("Объясни таблицу", "Кратко объясни, что в таблице и какие выводы")],
            self._ai_prompt, self._ai_answer,
            "ИИ видит текущий лист и сам меняет ячейки, формулы, сортирует, строит диаграммы и сводные. "
            "Отменить — Ctrl+Z.")

        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(6, 6, 6, 6)
        fr = QHBoxLayout()
        fr.addWidget(self.cell_lbl)
        fr.addWidget(QLabel("ƒx"))
        fr.addWidget(self.fbar, 1)
        cl.addLayout(fr)
        cl.addWidget(self.view, 1)
        tr = QHBoxLayout()
        tr.addWidget(self.tabs, 1)
        tr.addWidget(add_tab)
        cl.addLayout(tr)
        split = QSplitter()
        split.addWidget(center)
        split.addWidget(self.ai)
        split.setSizes([1000, 340])
        self.setCentralWidget(split)
        self.build_toolbar()
        self.status = QLabel()
        self.statusBar().addWidget(self.status)
        self.reload_tabs()
        if files:
            self.open_file(files[0])
        self.update_title()

    # ------------------------------------------------------------ панель
    def _act(self, tb, text, fn, sc=None, tip=""):
        a = QAction(text, self)
        a.triggered.connect(fn)
        if sc:
            a.setShortcut(QKeySequence(sc))
        a.setToolTip(tip or text)
        tb.addAction(a)
        return a

    def build_toolbar(self):
        t = QToolBar("Файл")
        self.addToolBar(t)
        self._act(t, "📄 Новая", self.new_book, "Ctrl+N")
        self._act(t, "📂 Открыть", self.open_dialog, "Ctrl+O")
        self._act(t, "💾 Сохранить", self.save, "Ctrl+S")
        self._act(t, "Сохранить как…", self.save_as, "Ctrl+Shift+S")
        self._act(t, "📕 В PDF", self.export_pdf)
        from .. import share
        share.editor_actions(self, t, self._send_file, print_fn=self.print_sheet)
        t.addSeparator()
        self._act(t, "↶", self.undo, "Ctrl+Z", "Отменить")
        self._act(t, "↷", self.redo, "Ctrl+Y", "Повторить")
        self._act(t, "Копировать", self.copy, "Ctrl+C")
        self._act(t, "Вставить", self.paste, "Ctrl+V")
        self._act(t, "Вырезать", self.cut, "Ctrl+X")
        clear = QAction(self)
        clear.setShortcut(QKeySequence(Qt.Key_Delete))
        clear.triggered.connect(self.clear_cells)
        self.addAction(clear)
        self.addToolBarBreak()
        t2 = QToolBar("Формат")
        self.addToolBar(t2)
        self._act(t2, "Ж", lambda: self.toggle_style("bold"), "Ctrl+B", "Жирный")
        self._act(t2, "К", lambda: self.toggle_style("italic"), "Ctrl+I", "Курсив")
        self._act(t2, "🎨 Заливка", lambda: self.pick_color("bg"))
        self._act(t2, "A Цвет текста", lambda: self.pick_color("fg"))
        self._act(t2, "⯇", lambda: self.set_style("align", "left"), None, "Влево")
        self._act(t2, "≡", lambda: self.set_style("align", "center"), None, "По центру")
        self._act(t2, "⯈", lambda: self.set_style("align", "right"), None, "Вправо")
        self.fmt_box = QComboBox()
        self.fmt_box.addItems(NUM_FORMATS)
        self.fmt_box.activated.connect(lambda i: self.set_style("fmt", NUM_FORMATS[i]))
        t2.addWidget(self.fmt_box)
        t2.addSeparator()
        self._act(t2, "Σ Автосумма", self.autosum, "Alt+=")
        self._act(t2, "А→Я", lambda: self.sort_col(False), None, "Сортировать по столбцу")
        self._act(t2, "Я→А", lambda: self.sort_col(True))
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("🔎 фильтр по столбцу")
        self.filter_edit.setMaximumWidth(170)
        self.filter_edit.textChanged.connect(self.apply_filter)
        t2.addWidget(self.filter_edit)
        self._act(t2, "＋строка", self.insert_row)
        self._act(t2, "－строка", self.delete_row)
        self._act(t2, "＋столбец", self.insert_col)
        self._act(t2, "－столбец", self.delete_col)
        self._act(t2, "📈 Диаграмма", self.chart_dialog)
        self._act(t2, "▦ Сводная", self.pivot_dialog)
        self._act(t2, "⇊ Объединить листы", self.merge_sheets)
        self._act(t2, "↔ Ширина по тексту", self.autofit)

    # ------------------------------------------------------------ листы
    @property
    def sh(self) -> Sheet:
        return self.book.sheets[max(0, self.tabs.currentIndex())]

    def reload_tabs(self, select: int = 0):
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for s in self.book.sheets:
            self.tabs.addTab(s.name)
        self.tabs.blockSignals(False)
        self.tabs.setCurrentIndex(min(select, len(self.book.sheets) - 1))
        self.switch_sheet(self.tabs.currentIndex())

    def switch_sheet(self, i: int):
        if i < 0:
            return
        sh = self.book.sheets[i]
        self.model = SheetModel(self.book, sh, self)
        self.view.setModel(self.model)
        self.view.selectionModel().currentChanged.connect(self.on_current)
        self.view.selectionModel().selectionChanged.connect(lambda *a: self.update_status())
        for c, w in sh.widths.items():
            self.view.setColumnWidth(c, w)
        self.on_current(self.view.currentIndex())
        self.filter_edit.clear()

    def add_sheet(self, name: str | None = None, cells: dict | None = None) -> Sheet:
        base = name or f"Лист{len(self.book.sheets) + 1}"
        n, k = base, 2
        while self.book.sheet(n):
            n, k = f"{base} ({k})", k + 1
        s = Sheet(n, dict(cells or {}))
        self.book.sheets.append(s)
        self.reload_tabs(len(self.book.sheets) - 1)
        self.mark()
        return s

    def rename_sheet(self, i: int):
        if i < 0:
            return
        name, ok = QInputDialog.getText(self, "Лист", "Новое имя листа:", text=self.book.sheets[i].name)
        if ok and name.strip() and not self.book.sheet(name.strip()):
            self.book.sheets[i].name = name.strip()[:31]
            self.tabs.setTabText(i, self.book.sheets[i].name)
            self.book.invalidate()
            self.mark()

    def _col_resized(self, c, old, new):
        self.sh.widths[c] = new

    # ------------------------------------------------------------ ячейки и отмена
    def set_cells(self, sheet: Sheet, changes: dict, record: bool = True):
        undo = []
        for k, v in changes.items():
            undo.append((sheet.name, k, sheet.cells.get(k)))
            if v is None or v == "":
                sheet.cells.pop(k, None)
            else:
                sheet.cells[k] = v
        if record:
            self.undo_stack.append(undo)
            self.redo_stack.clear()
        self.book.invalidate()
        self.model.refresh() if sheet is self.sh else None
        self.mark()
        self.on_current(self.view.currentIndex())

    def _swap(self, src: list, dst: list):
        if not src:
            return
        ops = src.pop()
        back = []
        for name, k, v in ops:
            sh = self.book.sheet(name)
            if sh is None:
                continue
            back.append((name, k, sh.cells.get(k)))
            if v is None:
                sh.cells.pop(k, None)
            else:
                sh.cells[k] = v
        dst.append(back)
        self.book.invalidate()
        self.model.refresh()
        self.mark()

    def undo(self):
        self._swap(self.undo_stack, self.redo_stack)

    def redo(self):
        self._swap(self.redo_stack, self.undo_stack)

    def mark(self):
        self.modified = True
        self.update_title()

    def on_current(self, idx):
        if not idx.isValid():
            return
        r, c = idx.row(), idx.column()
        self.cell_lbl.setText(cell_name(r, c))
        raw = self.sh.cells.get((r, c))
        self.fbar.setText("" if raw is None else (raw if isinstance(raw, str) else fmt_value(raw, None)))
        f = self.sh.styles.get((r, c), {}).get("fmt", "Общий")
        self.fmt_box.setCurrentText(f)
        self.update_status()

    def commit_fbar(self):
        idx = self.view.currentIndex()
        if idx.isValid():
            self.set_cells(self.sh, {(idx.row(), idx.column()): parse_input(self.fbar.text())})
            self.view.setCurrentIndex(self.model.index(idx.row() + 1, idx.column()))
            self.view.setFocus()

    def selected(self) -> list[tuple[int, int]]:
        return sorted({(i.row(), i.column()) for i in self.view.selectedIndexes()}) or \
            ([(self.view.currentIndex().row(), self.view.currentIndex().column())] if self.view.currentIndex().isValid() else [])

    def update_status(self):
        nums = []
        for r, c in self.selected()[:20000]:
            v = self.book.value(self.sh.name, r, c)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                nums.append(float(v))
        if len(nums) > 1:
            self.status.setText(f"Сумма: {fmt_value(sum(nums), None)}   Среднее: {fmt_value(sum(nums) / len(nums), None)}"
                                f"   Количество: {len(nums)}")
        else:
            rows, cols = self.sh.used()
            self.status.setText(f"Заполнено строк: {rows}, столбцов: {cols}")

    def toggle_style(self, key):
        cells = self.selected()
        on = not all(self.sh.styles.get(k, {}).get(key) for k in cells)
        for k in cells:
            self.sh.styles.setdefault(k, {})[key] = on
        self.model.refresh()
        self.mark()

    def set_style(self, key, val):
        for k in self.selected():
            self.sh.styles.setdefault(k, {})[key] = val
        self.model.refresh()
        self.mark()

    def pick_color(self, key):
        col = QColorDialog.getColor(QColor("#fff59d"), self)
        if col.isValid():
            self.set_style(key, col.name())

    def clear_cells(self):
        if self.view.state() == QTableView.EditingState:
            return
        self.set_cells(self.sh, {k: None for k in self.selected()})

    def copy(self, cut=False):
        cells = self.selected()
        if not cells:
            return
        r0, r1 = min(r for r, _ in cells), max(r for r, _ in cells)
        c0, c1 = min(c for _, c in cells), max(c for _, c in cells)
        lines = []
        for r in range(r0, r1 + 1):
            lines.append("\t".join(fmt_value(self.book.value(self.sh.name, r, c), None) for c in range(c0, c1 + 1)))
        QApplication.clipboard().setText("\n".join(lines))
        self._clip = (r0, c0, {(r - r0, c - c0): self.sh.cells.get((r, c)) for r, c in cells})
        if cut:
            self.clear_cells()

    def cut(self):
        self.copy(cut=True)

    def paste(self):
        idx = self.view.currentIndex()
        if not idx.isValid():
            return
        text = QApplication.clipboard().text()
        changes = {}
        clip = getattr(self, "_clip", None)
        if clip and text == "\n".join("\t".join(fmt_value(self.book.value(self.sh.name, clip[0] + dr, clip[1] + dc), None)
                                                for dc in range(max(c for _, c in clip[2]) + 1))
                                      for dr in range(max(r for r, _ in clip[2]) + 1)):
            for (dr, dc), raw in clip[2].items():
                if isinstance(raw, str) and raw.startswith("="):
                    raw = shift_formula(raw, idx.row() - clip[0], idx.column() - clip[1])
                changes[(idx.row() + dr, idx.column() + dc)] = raw
        else:
            for dr, line in enumerate(text.rstrip("\n").split("\n")):
                for dc, val in enumerate(line.split("\t")):
                    changes[(idx.row() + dr, idx.column() + dc)] = parse_input(val)
        self.set_cells(self.sh, changes)

    def autosum(self):
        idx = self.view.currentIndex()
        if not idx.isValid():
            return
        r, c = idx.row(), idx.column()
        top = r - 1
        while top >= 0 and isinstance(self.book.value(self.sh.name, top, c), (int, float)):
            top -= 1
        if top + 1 <= r - 1:
            f = f"=СУММ({cell_name(top + 1, c)}:{cell_name(r - 1, c)})"
        else:
            left = c - 1
            while left >= 0 and isinstance(self.book.value(self.sh.name, r, left), (int, float)):
                left -= 1
            f = f"=СУММ({cell_name(r, left + 1)}:{cell_name(r, c - 1)})" if left + 1 <= c - 1 else "=СУММ()"
        self.set_cells(self.sh, {(r, c): f})

    # ------------------------------------------------------------ строки и столбцы
    def _shift(self, axis: int, at: int, delta: int):
        sh = self.sh
        newc, news = {}, {}
        for (r, c), v in sh.cells.items():
            k = (r, c)
            pos = k[axis]
            if delta < 0 and pos == at:
                continue
            if pos >= at + (1 if delta < 0 else 0):
                k = (r + delta, c) if axis == 0 else (r, c + delta)
            if isinstance(v, str) and v.startswith("="):
                v = self._shift_refs(v, axis, at, delta)
            newc[k] = v
        for (r, c), v in sh.styles.items():
            k = (r, c)
            pos = k[axis]
            if delta < 0 and pos == at:
                continue
            if pos >= at + (1 if delta < 0 else 0):
                k = (r + delta, c) if axis == 0 else (r, c + delta)
            news[k] = v
        before = dict(sh.cells)
        sh.cells, sh.styles = newc, news
        keys = set(before) | set(newc)
        self.undo_stack.append([(sh.name, k, before.get(k)) for k in keys])
        self.book.invalidate()
        self.model.refresh()
        self.mark()

    @staticmethod
    def _shift_refs(f: str, axis: int, at: int, delta: int) -> str:
        def rep(m):
            cabs, col, rabs, row = m.groups()
            r, c = int(row) - 1, col_to_idx(col)
            if axis == 0 and r >= at:
                r += delta
            if axis == 1 and c >= at:
                c += delta
            return f"{cabs}{idx_to_col(max(c, 0))}{rabs}{max(r, 0) + 1}"
        return re.sub(r"(\$?)([A-Za-z]{1,3})(\$?)(\d+)(?![\w(])", rep, f)

    def insert_row(self):
        self._shift(0, max(0, self.view.currentIndex().row()), 1)

    def delete_row(self):
        self._shift(0, max(0, self.view.currentIndex().row()), -1)

    def insert_col(self):
        self._shift(1, max(0, self.view.currentIndex().column()), 1)

    def delete_col(self):
        self._shift(1, max(0, self.view.currentIndex().column()), -1)

    # ------------------------------------------------------------ сортировка и фильтр
    def _has_header(self) -> bool:
        rows, cols = self.sh.used()
        if rows < 2:
            return False
        first = [self.sh.cells.get((0, c)) for c in range(cols)]
        return all(v is None or isinstance(v, str) for v in first) and any(isinstance(v, str) for v in first)

    def sort_col(self, desc: bool, col: int | None = None, header: bool | None = None):
        c = self.view.currentIndex().column() if col is None else col
        if c < 0:
            return
        rows, cols = self.sh.used()
        start = 1 if (self._has_header() if header is None else header) else 0
        while rows > start and str(self.sh.cells.get((rows - 1, 0), "")).strip().lower() in TOTAL_WORDS:
            rows -= 1  # строки «Итого» внизу не сортируем
        data = [[self.sh.cells.get((r, cc)) for cc in range(cols)] for r in range(start, rows)]
        sty = [[self.sh.styles.get((r, cc)) for cc in range(cols)] for r in range(start, rows)]

        def key(i):
            v = self.book.value(self.sh.name, start + i, c)
            if v is None or v == "":
                return (2, 0, "")
            if isinstance(v, (int, float)):
                return (0, float(v), "")
            return (1, 0, str(v).lower())
        order = sorted(range(len(data)), key=key, reverse=desc)
        if desc:  # пустые всё равно вниз
            order = [i for i in order if key(i)[0] != 2] + [i for i in order if key(i)[0] == 2]
        changes = {}
        for new_r, old_i in enumerate(order):
            for cc in range(cols):
                changes[(start + new_r, cc)] = data[old_i][cc]
                if sty[old_i][cc]:
                    self.sh.styles[(start + new_r, cc)] = sty[old_i][cc]
                else:
                    self.sh.styles.pop((start + new_r, cc), None)
        self.set_cells(self.sh, changes)

    def apply_filter(self, text: str):
        c = max(0, self.view.currentIndex().column())
        start = 1 if self._has_header() else 0
        t = text.strip().lower()
        for r in range(self.model.rowCount()):
            hide = bool(t) and r >= start and t not in fmt_value(self.book.value(self.sh.name, r, c), None).lower()
            self.view.setRowHidden(r, hide)

    def autofit(self):
        self.view.resizeColumnsToContents()
        for c in range(self.model.columnCount()):
            self.sh.widths[c] = min(400, max(60, self.view.columnWidth(c)))
            self.view.setColumnWidth(c, self.sh.widths[c])

    # ------------------------------------------------------------ диаграмма и сводная
    def _range_from_selection(self) -> str:
        cells = self.selected()
        if len(cells) < 2:
            rows, cols = self.sh.used()
            return f"A1:{cell_name(max(rows - 1, 0), max(cols - 1, 0))}"
        r0, r1 = min(r for r, _ in cells), max(r for r, _ in cells)
        c0, c1 = min(c for _, c in cells), max(c for _, c in cells)
        return f"{cell_name(r0, c0)}:{cell_name(r1, c1)}"

    def chart_data(self, rng: str):
        a, b = rng.split(":")
        r0, c0 = parse_ref(a)
        r1, c1 = parse_ref(b)
        v = lambda r, c: self.book.value(self.sh.name, r, c)
        header = all(not isinstance(v(r0, c), (int, float)) for c in range(c0, c1 + 1))
        first_r = r0 + 1 if header else r0
        label_col = c0 if any(isinstance(v(r, c0), str) for r in range(first_r, r1 + 1)) else None
        val_cols = [c for c in range(c0, c1 + 1) if c != label_col]
        labels = [fmt_value(v(r, label_col), None) if label_col is not None else str(r - first_r + 1)
                  for r in range(first_r, r1 + 1)]
        series = []
        for c in val_cols:
            vals = []
            for r in range(first_r, r1 + 1):
                x = v(r, c)
                vals.append(float(x) if isinstance(x, (int, float)) else 0.0)
            name = fmt_value(v(r0, c), None) if header else idx_to_col(c)
            series.append((name, vals))
        return labels, series

    def chart_dialog(self, kind: str | None = None, rng: str | None = None, title: str | None = None, ask=True):
        rng = rng or self._range_from_selection()
        if ask:
            dlg = QDialog(self)
            dlg.setWindowTitle("Диаграмма")
            lay = QFormLayout(dlg)
            kb = QComboBox()
            kb.addItems(["Столбцы", "Линия", "Круговая"])
            if kind:
                kb.setCurrentText(kind)
            re_ = QLineEdit(rng)
            te = QLineEdit(title or "")
            lay.addRow("Тип:", kb)
            lay.addRow("Диапазон:", re_)
            lay.addRow("Название:", te)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            lay.addRow(bb)
            if dlg.exec() != QDialog.Accepted:
                return
            kind, rng, title = kb.currentText(), re_.text().strip(), te.text().strip()
        kind = kind or "Столбцы"
        try:
            labels, series = self.chart_data(rng)
        except Exception:
            QMessageBox.warning(self, APP_NAME, "Не понял диапазон. Пример: A1:C10")
            return
        win = QMainWindow(self)
        win.setWindowTitle(f"📈 {title or 'Диаграмма'}")
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.addWidget(ChartView(kind, labels, series, title or ""))
        lbl = QLabel("Диаграмма сохранится в файл .xlsx и будет видна в Excel.")
        lbl.setObjectName("muted")
        bl.addWidget(lbl)
        win.setCentralWidget(box)
        win.resize(760, 520)
        win.show()
        self.sh.charts.append({"type": kind, "range": rng, "title": title or ""})
        self.mark()

    def pivot_dialog(self):
        rows, cols = self.sh.used()
        if rows < 2:
            QMessageBox.information(self, APP_NAME, "Нужна таблица с заголовками в первой строке.")
            return
        heads = [fmt_value(self.sh.cells.get((0, c)), None) or idx_to_col(c) for c in range(cols)]
        dlg = QDialog(self)
        dlg.setWindowTitle("Сводная таблица")
        lay = QFormLayout(dlg)
        g, v, a = QComboBox(), QComboBox(), QComboBox()
        g.addItems(heads)
        v.addItems(heads)
        if cols > 1:
            v.setCurrentIndex(cols - 1)
        a.addItems(["Сумма", "Среднее", "Количество", "Минимум", "Максимум"])
        lay.addRow("Группировать по:", g)
        lay.addRow("Значения из:", v)
        lay.addRow("Считать:", a)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec() == QDialog.Accepted:
            self.make_pivot(g.currentIndex(), v.currentIndex(), a.currentText())

    def make_pivot(self, gcol: int, vcol: int, agg: str):
        rows, _ = self.sh.used()
        groups: dict[str, list[float]] = {}
        for r in range(1, rows):
            key = fmt_value(self.book.value(self.sh.name, r, gcol), None)
            if key == "" or key.strip().lower() in TOTAL_WORDS:
                continue
            x = self.book.value(self.sh.name, r, vcol)
            groups.setdefault(key, [])
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                groups[key].append(float(x))
            elif agg == "Количество":
                groups[key].append(1.0)
        fn = {"Сумма": sum, "Среднее": lambda l: sum(l) / len(l) if l else 0, "Количество": len,
              "Минимум": lambda l: min(l) if l else 0, "Максимум": lambda l: max(l) if l else 0}[agg]
        gname = fmt_value(self.sh.cells.get((0, gcol)), None)
        vname = fmt_value(self.sh.cells.get((0, vcol)), None)
        cells = {(0, 0): gname, (0, 1): f"{agg}: {vname}"}
        for i, (k, vals) in enumerate(sorted(groups.items(), key=lambda kv: -fn(kv[1])), 1):
            cells[(i, 0)] = k
            cells[(i, 1)] = round(fn(vals), 6)
        n = len(groups) + 1
        cells[(n, 0)] = "Итого"
        cells[(n, 1)] = f"=СУММ(B2:B{n})" if agg in ("Сумма", "Количество") else None
        s = self.add_sheet(f"Сводная {gname}"[:31], {k: v for k, v in cells.items() if v is not None})
        for c in (0, 1):
            s.styles[(0, c)] = {"bold": True, "bg": "#dfe7ff"}
            s.styles[(n, c)] = {"bold": True}
        self.model.refresh()

    def merge_sheets(self):
        if len(self.book.sheets) < 2:
            QMessageBox.information(self, APP_NAME, "В книге один лист, объединять нечего.")
            return
        out, r, header, width = {}, 0, None, 0
        for s in self.book.sheets:
            rows, cols = s.used()
            if not rows:
                continue
            first = tuple(fmt_value(self.book.value(s.name, 0, c), None) for c in range(cols))
            start = 0
            if header is None:
                header, width = first, cols
                for c in range(cols):
                    out[(0, c)] = first[c]
                out[(0, cols)] = "Лист"
                r, start = 1, 1
            elif first == header:
                start = 1
            for rr in range(start, rows):
                vals = [self.book.value(s.name, rr, c) for c in range(cols)]
                if all(v in (None, "") for v in vals):
                    continue
                for c, v in enumerate(vals):
                    if v not in (None, ""):
                        out[(r, c)] = v
                out[(r, max(width, cols))] = s.name
                r += 1
        new = self.add_sheet("Все листы", out)
        for c in range(width + 1):
            new.styles[(0, c)] = {"bold": True, "bg": "#dfe7ff"}
        self.model.refresh()

    # ------------------------------------------------------------ файлы
    def update_title(self):
        name = Path(self.path).name if self.path else "Новая таблица"
        self.setWindowTitle(f"📊 {name}{' •' if self.modified else ''} — {APP_NAME}")

    def confirm_discard(self) -> bool:
        if not self.modified:
            return True
        r = QMessageBox.question(self, APP_NAME, "Сохранить изменения?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        e.accept() if self.confirm_discard() else e.ignore()

    def new_book(self):
        if self.main:
            self.main.open_tool("sheet_editor", [])

    def open_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, "Открыть таблицу", "",
                                           "Таблицы (*.xlsx *.xlsm *.xls *.ods *.csv *.tsv *.txt);;Все файлы (*)")
        if p:
            if not self.path and not any(s.cells for s in self.book.sheets):
                self.open_file(p)
            elif self.main:
                self.main.open_tool("sheet_editor", [p])

    def open_file(self, path: str):
        try:
            self.book = load_book(path)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось открыть: {e}")
            return
        ext = Path(path).suffix.lower()
        self.path = path if ext in (".xlsx", ".xlsm", ".csv") else None
        self.opened_from = path
        self.modified = False
        self.undo_stack.clear()
        self.reload_tabs()
        push_recent("recent_files", [path])
        self.update_title()

    def save(self) -> bool:
        return self.write(self.path) if self.path else self.save_as()

    def save_as(self) -> bool:
        base = self.path or getattr(self, "opened_from", None) or str(Path.home() / "Documents" / "Таблица.xlsx")
        p, flt = QFileDialog.getSaveFileName(self, "Сохранить как", str(Path(base).with_suffix(".xlsx")),
                                             "Excel (*.xlsx);;CSV (*.csv);;PDF (*.pdf)")
        if not p:
            return False
        if Path(p).suffix.lower() == ".pdf":
            return self.export_pdf(p)
        if not Path(p).suffix:
            p += ".csv" if flt.startswith("CSV") else ".xlsx"
        if self.write(p):
            self.path = p
            self.update_title()
            return True
        return False

    def write(self, p: str) -> bool:
        try:
            from ..history import snapshot
            snapshot(p, "перед сохранением")
        except Exception:
            pass
        try:
            if Path(p).suffix.lower() == ".csv":
                rows, cols = self.sh.used()
                with open(p, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh, delimiter=";")
                    for r in range(rows):
                        w.writerow([fmt_value(self.book.value(self.sh.name, r, c), None) for c in range(cols)])
            else:
                save_book(self.book, p)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось сохранить: {e}")
            return False
        self.modified = False
        self.update_title()
        push_recent("recent_outputs", [p])
        self.statusBar().showMessage(f"Сохранено: {p}", 5000)
        return True

    def _send_file(self) -> str:
        if self.path and not self.modified and Path(self.path).exists():
            return self.path
        from .. import share
        stem = Path(self.path or getattr(self, "opened_from", "") or "Таблица").stem or "Таблица"
        out = share.outgoing_path(stem + ".xlsx")
        save_book(self.book, str(out))
        return str(out)

    def _sheet_html(self) -> str:
        import html as _h
        rows, cols = self.sh.used()
        out = ["<table border='1' cellspacing='0' cellpadding='3' style='border-collapse:collapse;font-size:9pt'>"]
        for r in range(rows):
            out.append("<tr>" + "".join(f"<td>{_h.escape(fmt_value(self.book.value(self.sh.name, r, c), self.sh.styles.get((r, c), {}).get('fmt')))}</td>" for c in range(cols))
                       + "</tr>")
        out.append("</table>")
        return "".join(out)

    def print_sheet(self):
        """Печать с выбором принтера. С Excel/LibreOffice — точно как в таблице, иначе простой сеткой."""
        from .. import share
        from ..office_engine import find_soffice, has_ms_office
        if has_ms_office("Excel.Application") or find_soffice():
            share.print_files(self, [self._send_file()])
            return
        from PySide6.QtGui import QTextDocument
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        pr = QPrinter(QPrinter.HighResolution)
        dlg = QPrintDialog(pr, self)
        dlg.setWindowTitle("Печать — выбери принтер")
        if dlg.exec() == QPrintDialog.Accepted:
            d = QTextDocument()
            d.setHtml(self._sheet_html())
            d.print_(pr)

    def export_pdf(self, target: str | None = None) -> bool:
        from ..office_engine import find_soffice, has_ms_office, to_pdf
        if not (has_ms_office("Excel.Application") or find_soffice()):
            QMessageBox.information(self, APP_NAME, "Для PDF из таблицы нужен MS Excel или бесплатный LibreOffice.")
            return False
        if not target:
            base = Path(self.path or getattr(self, "opened_from", "") or Path.home() / "Documents" / "Таблица")
            target, _ = QFileDialog.getSaveFileName(self, "PDF", str(base.with_suffix(".pdf")), "PDF (*.pdf)")
            if not target:
                return False
        import tempfile
        tmp = Path(tempfile.mkdtemp()) / "table.xlsx"
        try:
            save_book(self.book, str(tmp))
            to_pdf(tmp, target)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Не получилось: {e}")
            return False
        from ..gui import open_path
        open_path(target)
        return True

    # ------------------------------------------------------------ ИИ
    def snapshot(self, limit_rows: int = 120) -> str:
        rows, cols = self.sh.used()
        out = []
        for r in range(min(rows, limit_rows)):
            vals = []
            for c in range(cols):
                raw = self.sh.cells.get((r, c))
                v = self.book.value(self.sh.name, r, c)
                s = fmt_value(v, None)
                if isinstance(raw, str) and raw.startswith("="):
                    s += f" [{raw}]"
                vals.append(f"{cell_name(r, c)}={s}" if s else "")
            out.append(" | ".join(x for x in vals if x))
        more = f"\n… ещё {rows - limit_rows} строк" if rows > limit_rows else ""
        return "\n".join(out) + more

    def _ai_prompt(self, request: str):
        rows, cols = self.sh.used()
        system = (
            "Ты ИИ внутри редактора таблиц (как Excel). Формулы пиши как в Excel, можно русские имена (СУММ, ЕСЛИ, ВПР), "
            "аргументы через ;. Отвечай ТОЛЬКО одним JSON:\n"
            '{"actions":[...], "say":"коротко по-русски, что сделал"} или {"answer":"ответ, если это просто вопрос"}.\n'
            "Действия:\n"
            '{"op":"set","cell":"C1","value":"Итого"}  — значение или формула ("=A1*B1")\n'
            '{"op":"set_range","start":"A1","values":[["Имя","Сумма"],["Иван",10]]}\n'
            '{"op":"fill_down","cell":"C2","formula":"=A2*B2","to_row":50}  — протянуть формулу вниз до строки\n'
            '{"op":"sort","col":"B","desc":true}\n'
            '{"op":"style","range":"A1:D1","bold":true,"bg":"#dfe7ff","fmt":"Деньги ₽"} (fmt из: ' + ", ".join(NUM_FORMATS) + ")\n"
            '{"op":"chart","type":"Столбцы|Линия|Круговая","range":"A1:B10","title":"..."}\n'
            '{"op":"pivot","group_col":"A","value_col":"C","agg":"Сумма|Среднее|Количество|Минимум|Максимум"}\n'
            '{"op":"new_sheet","name":"...","values":[[...]]}\n'
            '{"op":"insert_row","row":5} / {"op":"delete_row","row":5}\n'
            "Строки и столбцы считаются как в Excel (A1 — первая ячейка).")
        user = (f"Лист «{self.sh.name}», заполнено {rows} строк × {cols} столбцов. Выделено: {self._range_from_selection()}.\n"
                f"Содержимое (ячейка=значение [формула]):\n{self.snapshot()}\n\nПросьба: {request}")
        return system, user

    def _ai_answer(self, ans: str, request: str):
        from ..ai import extract_json
        data = extract_json(ans)
        if isinstance(data, dict) and data.get("answer"):
            return str(data["answer"])
        acts = data.get("actions", []) if isinstance(data, dict) else data
        self.apply_actions(acts)
        return "✔ " + str(data.get("say", "Готово")) + "\n\nОтменить — Ctrl+Z." if isinstance(data, dict) else "✔ Готово"

    def apply_actions(self, acts: list[dict]):
        changes: dict = {}
        sh = self.sh

        def flush():
            if changes:
                self.set_cells(sh, dict(changes))
                changes.clear()
        for a in acts:
            op = a.get("op")
            if op == "set":
                r, c = parse_ref(a["cell"])
                changes[(r, c)] = parse_input(str(a.get("value", ""))) if not isinstance(a.get("value"), (int, float)) else a["value"]
            elif op == "set_range":
                r0, c0 = parse_ref(a.get("start", "A1"))
                for dr, row in enumerate(a.get("values", [])):
                    for dc, v in enumerate(row):
                        changes[(r0 + dr, c0 + dc)] = v if isinstance(v, (int, float)) else parse_input(str(v))
            elif op == "fill_down":
                r0, c0 = parse_ref(a["cell"])
                f = str(a.get("formula") or sh.cells.get((r0, c0)) or "")
                last = int(a.get("to_row") or sh.used()[0])
                for r in range(r0, max(r0, last - 1) + 1):
                    changes[(r, c0)] = shift_formula(f, r - r0, 0) if f.startswith("=") else f
            elif op == "style":
                flush()
                a_, b_ = (a["range"].split(":") + [a["range"]])[:2]
                r0, c0 = parse_ref(a_)
                r1, c1 = parse_ref(b_)
                for r in range(r0, r1 + 1):
                    for c in range(c0, c1 + 1):
                        st = sh.styles.setdefault((r, c), {})
                        for k in ("bold", "italic", "bg", "fg", "fmt", "align"):
                            if k in a:
                                st[k] = a[k]
            elif op == "sort":
                flush()
                self.sort_col(bool(a.get("desc")), col_to_idx(str(a.get("col", "A"))))
            elif op == "chart":
                flush()
                self.chart_dialog(a.get("type", "Столбцы"), a.get("range"), a.get("title", ""), ask=False)
            elif op == "pivot":
                flush()
                self.make_pivot(col_to_idx(a.get("group_col", "A")), col_to_idx(a.get("value_col", "B")),
                                a.get("agg", "Сумма"))
            elif op == "new_sheet":
                flush()
                cells = {}
                for r, row in enumerate(a.get("values", [])):
                    for c, v in enumerate(row):
                        cells[(r, c)] = v if isinstance(v, (int, float)) else parse_input(str(v))
                sh = self.add_sheet(a.get("name"), cells)
            elif op in ("insert_row", "delete_row"):
                flush()
                self._shift(0, int(a.get("row", 1)) - 1, 1 if op == "insert_row" else -1)
        flush()
        self.model.refresh()


# ---------------------------------------------------------------- загрузка и сохранение книги

def load_book(path: str) -> Book:
    ext = Path(path).suffix.lower()
    book = Book()
    if ext in (".xls", ".ods"):
        import tempfile
        from ..office_engine import convert_any
        tmp = Path(tempfile.mkdtemp()) / (Path(path).stem + ".xlsx")
        convert_any(path, "xlsx", tmp)
        path, ext = str(tmp), ".xlsx"
    if ext in (".csv", ".tsv", ".txt"):
        from ..textio import read_text_file
        text = read_text_file(path)
        try:
            d = csv.Sniffer().sniff(text[:5000], delimiters=";,\t|").delimiter
        except Exception:
            d = ";"
        sh = book.sheets[0]
        sh.name = Path(path).stem[:31]
        for r, row in enumerate(csv.reader(io.StringIO(text), delimiter=d)):
            for c, v in enumerate(row):
                pv = parse_input(v)
                if pv is not None:
                    sh.cells[(r, c)] = pv
        return book
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=False)
    try:
        wbv = load_workbook(path, data_only=True)
    except Exception:
        wbv = None
    book.sheets = []
    for ws in wb.worksheets:
        sh = Sheet(ws.title)
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                if v is None:
                    continue
                if hasattr(v, "strftime"):
                    v = v.strftime("%d.%m.%Y") if not getattr(v, "hour", 0) else v.strftime("%d.%m.%Y %H:%M")
                elif not isinstance(v, (int, float, str, bool)):
                    v = str(v)
                r, c = cell.row - 1, cell.column - 1
                sh.cells[(r, c)] = v
                st = {}
                if cell.font is not None and cell.font.b:
                    st["bold"] = True
                if cell.font is not None and cell.font.i:
                    st["italic"] = True
                try:
                    fg = cell.fill.fgColor.rgb if cell.fill and cell.fill.fill_type == "solid" else None
                    if isinstance(fg, str) and len(fg) == 8 and fg not in ("00000000", "FFFFFFFF"):
                        st["bg"] = "#" + fg[2:]
                except Exception:
                    pass
                nf = cell.number_format or ""
                if "%" in nf:
                    st["fmt"] = "Процент"
                elif "₽" in nf or "р." in nf:
                    st["fmt"] = "Деньги ₽"
                elif "$" in nf:
                    st["fmt"] = "Деньги $"
                elif nf in ("0.00", "#,##0.00"):
                    st["fmt"] = "Число 0,00"
                if st:
                    sh.styles[(r, c)] = st
        for letter, dim in ws.column_dimensions.items():
            if dim.width:
                try:
                    sh.widths[col_to_idx(letter)] = int(dim.width * 7.5)
                except Exception:
                    pass
        book.sheets.append(sh)
    return book or Book()


def save_book(book: Book, path: str) -> None:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from .formula import RU
    inv = {}
    for ru, en in RU.items():
        inv.setdefault(ru, en)
    wb = Workbook()
    wb.remove(wb.active)
    for sh in book.sheets:
        ws = wb.create_sheet(sh.name[:31])
        for (r, c), v in sh.cells.items():
            if isinstance(v, str) and v.startswith("="):
                v = to_excel_formula(v)
            cell = ws.cell(r + 1, c + 1, v)
            st = sh.styles.get((r, c))
            if st:
                if st.get("bold") or st.get("italic") or st.get("fg"):
                    cell.font = Font(bold=bool(st.get("bold")), italic=bool(st.get("italic")),
                                     color=st["fg"].lstrip("#").upper() if st.get("fg") else None)
                if st.get("bg"):
                    cell.fill = PatternFill("solid", fgColor=st["bg"].lstrip("#").upper())
                if st.get("fmt") in XL_FMT:
                    cell.number_format = XL_FMT[st["fmt"]]
                if st.get("align"):
                    cell.alignment = Alignment(horizontal=st["align"])
        for c, w in sh.widths.items():
            ws.column_dimensions[get_column_letter(c + 1)].width = max(4, w / 7.5)
        for i, ch in enumerate(sh.charts):
            try:
                a, b = ch["range"].split(":")
                r0, c0 = parse_ref(a)
                r1, c1 = parse_ref(b)
                kind = ch.get("type", "Столбцы")
                chart = PieChart() if kind == "Круговая" else LineChart() if kind == "Линия" else BarChart()
                chart.title = ch.get("title") or None
                data = Reference(ws, min_col=c0 + 2 if c1 > c0 else c0 + 1, min_row=r0 + 1, max_col=c1 + 1, max_row=r1 + 1)
                cats = Reference(ws, min_col=c0 + 1, min_row=r0 + 2, max_row=r1 + 1)
                chart.add_data(data, titles_from_data=True)
                if c1 > c0:
                    chart.set_categories(cats)
                ws.add_chart(chart, f"{get_column_letter(c1 + 3)}{2 + i * 18}")
            except Exception:
                pass
    wb.save(path)


def to_excel_formula(f: str) -> str:
    """Русские имена функций и ; → английские и , (так Excel хранит формулы в файле)."""
    from .formula import RU
    out, last = [], 0
    for m in re.finditer(r'"(?:[^"]|"")*"', f):
        out.append(_conv_part(f[last:m.start()], RU))
        out.append(m.group(0))
        last = m.end()
    out.append(_conv_part(f[last:], RU))
    return "".join(out)


def _conv_part(s: str, RU: dict) -> str:
    s = re.sub(r"([A-Za-zА-Яа-яЁё_][\wЁё.]*)(?=\s*\()", lambda m: RU.get(m.group(1).upper(), m.group(1).upper()), s)
    s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    return s.replace(";", ",")


def open_sheet(files, main):
    return SheetEditor(files, main)
