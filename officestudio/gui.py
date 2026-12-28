"""Интерфейс Office Studio (PySide6)."""
from __future__ import annotations

import importlib.util
import sys
import threading
import traceback
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSpinBox, QSplitter, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from . import ai
from .core import (
    APP_NAME, APP_VERSION, GROUP_BY_ID, GROUPS, TOOLS, Cancelled, Param, RunContext, Tool, UserError,
    coerce_params, default_params, get_setting, plugins_dir, push_recent, resource_dir, set_setting,
)

# ============================================================== темы

DARK = """
* { font-family: 'Segoe UI Variable Text', 'Segoe UI', 'Inter', 'Arial'; font-size: 10.5pt; }
QWidget { color: #e6e8f2; background: transparent; }
QMainWindow, QDialog { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0b1020, stop:0.55 #111633, stop:1 #1a1030); }
QToolTip { background: #1e2240; color: #e6e8f2; border: 1px solid #3b4270; border-radius: 6px; padding: 6px; }
QLineEdit, QPlainTextEdit, QTextBrowser, QListWidget, QComboBox, QSpinBox, QDoubleSpinBox {
  background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12); border-radius: 12px; padding: 7px 10px;
  selection-background-color: #6366f1; selection-color: white; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border: 1px solid #818cf8; background: rgba(255,255,255,0.09); }
QComboBox QAbstractItemView { background: #171b36; border: 1px solid #3b4270; selection-background-color: #4f46e5; }
QComboBox::drop-down { border: none; width: 22px; }
QPushButton { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.13); border-radius: 12px;
  padding: 8px 16px; font-weight: 600; }
QPushButton:hover { background: rgba(255,255,255,0.13); border: 1px solid rgba(165,180,252,0.6); }
QPushButton:pressed { background: rgba(99,102,241,0.35); }
QPushButton:disabled { color: #6b7194; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7); border: none; color: white; }
QPushButton#primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7c83ff, stop:1 #c084fc); }
QPushButton#primary:disabled { background: #3a3f6b; color: #aab; }
QPushButton#ghost { background: transparent; border: 1px solid transparent; }
QPushButton#ghost:hover { background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.15); }
QPushButton#chip { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 16px;
  padding: 6px 14px; font-weight: 500; }
QPushButton#chip:hover { border: 1px solid #818cf8; }
QPushButton#chip:checked { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7); border: none; color: white; }
QPushButton#recentChip { background: rgba(255,255,255,0.06); border-radius: 14px; padding: 6px 12px; font-weight: 500; }
QFrame#nav { background: rgba(10,14,32,0.72); border-bottom: 1px solid rgba(255,255,255,0.08); }
QLabel#logo { font-size: 15pt; font-weight: 800; color: #c7d2fe; }
QLabel#pill, QLabel#statPill { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.12);
  border-radius: 12px; padding: 4px 12px; color: #c7d2fe; }
QLineEdit#searchPill { border-radius: 18px; padding: 8px 16px; background: rgba(255,255,255,0.07); }
QLabel#heroSub { font-size: 13pt; color: #aeb5d6; }
QLabel#section { font-size: 17pt; font-weight: 800; color: #eef0ff; padding-top: 10px; }
QListWidget#dropZone { border: 1.5px dashed rgba(165,180,252,0.45); background: rgba(99,102,241,0.07); }
QFrame#aibox { background: rgba(99,102,241,0.12); border: 1px solid rgba(129,140,248,0.45); border-radius: 16px; }
QFrame#aiboxClear { background: transparent; border: none; }
QFrame#palette { background: rgba(17,21,44,0.97); border: 1px solid #4f46e5; border-radius: 18px; }
QLineEdit#paletteEdit { font-size: 14pt; padding: 12px 14px; border-radius: 14px; }
QListWidget#paletteList { border: none; background: transparent; font-size: 11.5pt; }
QListWidget#paletteList::item { padding: 9px 10px; border-radius: 10px; }
QListWidget#paletteList::item:selected { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f46e5, stop:1 #7c3aed); color: white; }
QListWidget::item:selected { background: rgba(99,102,241,0.45); color: white; border-radius: 6px; }
QLabel#muted { color: #9aa3c7; }
QLabel#h1 { font-size: 19pt; font-weight: 800; }
QLabel#h2 { font-size: 13pt; font-weight: 700; color: #dfe3ff; }
QProgressBar { border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; text-align: center; height: 16px; background: rgba(255,255,255,0.05); }
QProgressBar::chunk { border-radius: 8px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #ec4899); }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.18); border-radius: 5px; min-height: 40px; }
QScrollBar::handle:vertical:hover { background: rgba(165,180,252,0.6); }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: rgba(255,255,255,0.18); border-radius: 5px; min-width: 40px; }
QToolBar { background: rgba(10,14,32,0.6); border: none; border-bottom: 1px solid rgba(255,255,255,0.08); spacing: 4px; padding: 4px; }
QToolButton { background: transparent; border-radius: 8px; padding: 5px 8px; }
QToolButton:hover { background: rgba(255,255,255,0.1); }
QToolButton:checked { background: rgba(99,102,241,0.5); }
QStatusBar { background: rgba(10,14,32,0.6); color: #aeb5d6; }
QTabBar::tab { background: rgba(255,255,255,0.06); padding: 6px 14px; border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 2px; }
QTabBar::tab:selected { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7); color: white; }
QSplitter::handle { background: rgba(255,255,255,0.06); }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px; border: 1px solid rgba(255,255,255,0.3); background: rgba(255,255,255,0.05); }
QCheckBox::indicator:checked { background: #6366f1; border: 1px solid #818cf8; }
QMenu { background: #171b36; border: 1px solid #3b4270; } QMenu::item:selected { background: #4f46e5; }
"""

LIGHT = """
* { font-family: 'Segoe UI Variable Text', 'Segoe UI', 'Inter', 'Arial'; font-size: 10.5pt; }
QWidget { color: #1e2238; background: transparent; }
QMainWindow, QDialog { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f5f7ff, stop:0.6 #eef1fb, stop:1 #fbf0fa); }
QToolTip { background: #ffffff; color: #1e2238; border: 1px solid #c7d2fe; border-radius: 6px; padding: 6px; }
QLineEdit, QPlainTextEdit, QTextBrowser, QListWidget, QComboBox, QSpinBox, QDoubleSpinBox {
  background: rgba(255,255,255,0.85); border: 1px solid #d6dbee; border-radius: 12px; padding: 7px 10px;
  selection-background-color: #6366f1; selection-color: white; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border: 1px solid #6366f1; background: white; }
QComboBox QAbstractItemView { background: white; border: 1px solid #c7d2fe; selection-background-color: #6366f1; selection-color: white; }
QComboBox::drop-down { border: none; width: 22px; }
QPushButton { background: rgba(255,255,255,0.9); border: 1px solid #d6dbee; border-radius: 12px; padding: 8px 16px; font-weight: 600; }
QPushButton:hover { background: #eef0ff; border: 1px solid #a5b4fc; }
QPushButton:pressed { background: #e0e7ff; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f46e5, stop:1 #9333ea); border: none; color: white; }
QPushButton#primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7); }
QPushButton#primary:disabled { background: #c7cbe0; color: white; }
QPushButton#ghost { background: transparent; border: 1px solid transparent; }
QPushButton#ghost:hover { background: rgba(99,102,241,0.08); border: 1px solid #c7d2fe; }
QPushButton#chip { background: rgba(255,255,255,0.8); border: 1px solid #dde2f2; border-radius: 16px; padding: 6px 14px; font-weight: 500; }
QPushButton#chip:hover { border: 1px solid #6366f1; }
QPushButton#chip:checked { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f46e5, stop:1 #9333ea); border: none; color: white; }
QPushButton#recentChip { background: white; border-radius: 14px; padding: 6px 12px; font-weight: 500; }
QFrame#nav { background: rgba(255,255,255,0.78); border-bottom: 1px solid #e2e6f3; }
QLabel#logo { font-size: 15pt; font-weight: 800; color: #3730a3; }
QLabel#pill, QLabel#statPill { background: white; border: 1px solid #e0e4f2; border-radius: 12px; padding: 4px 12px; color: #4338ca; }
QLineEdit#searchPill { border-radius: 18px; padding: 8px 16px; }
QLabel#heroSub { font-size: 13pt; color: #535a7a; }
QLabel#section { font-size: 17pt; font-weight: 800; color: #1e1b4b; padding-top: 10px; }
QListWidget#dropZone { border: 1.5px dashed #a5b4fc; background: rgba(99,102,241,0.05); }
QFrame#aibox { background: #eef0ff; border: 1px solid #c7d2fe; border-radius: 16px; }
QFrame#aiboxClear { background: transparent; border: none; }
QFrame#palette { background: rgba(255,255,255,0.98); border: 1px solid #6366f1; border-radius: 18px; }
QLineEdit#paletteEdit { font-size: 14pt; padding: 12px 14px; border-radius: 14px; }
QListWidget#paletteList { border: none; background: transparent; font-size: 11.5pt; }
QListWidget#paletteList::item { padding: 9px 10px; border-radius: 10px; }
QListWidget#paletteList::item:selected { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f46e5, stop:1 #9333ea); color: white; }
QListWidget::item:selected { background: #6366f1; color: white; border-radius: 6px; }
QLabel#muted { color: #6b7193; }
QLabel#h1 { font-size: 19pt; font-weight: 800; }
QLabel#h2 { font-size: 13pt; font-weight: 700; color: #312e81; }
QProgressBar { border: 1px solid #d6dbee; border-radius: 8px; text-align: center; height: 16px; background: white; }
QProgressBar::chunk { border-radius: 8px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #ec4899); }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(30,34,56,0.2); border-radius: 5px; min-height: 40px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: rgba(30,34,56,0.2); border-radius: 5px; min-width: 40px; }
QToolBar { background: rgba(255,255,255,0.8); border: none; border-bottom: 1px solid #e2e6f3; spacing: 4px; padding: 4px; }
QToolButton { background: transparent; border-radius: 8px; padding: 5px 8px; }
QToolButton:hover { background: #eef0ff; }
QToolButton:checked { background: #c7d2fe; }
QStatusBar { background: rgba(255,255,255,0.8); color: #535a7a; }
QTabBar::tab { background: white; padding: 6px 14px; border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 2px; }
QTabBar::tab:selected { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f46e5, stop:1 #9333ea); color: white; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px; border: 1px solid #b9c0dd; background: white; }
QCheckBox::indicator:checked { background: #6366f1; border: 1px solid #4f46e5; }
QMenu { background: white; border: 1px solid #c7d2fe; } QMenu::item:selected { background: #6366f1; color: white; }
"""


def apply_theme(app: QApplication) -> None:
    from PySide6.QtGui import QColor, QPalette
    dark = get_setting("theme", "dark") == "dark"
    app.setStyleSheet(DARK if dark else LIGHT)
    pal = app.palette()
    pal.setColor(QPalette.Link, QColor("#8fb0ff" if dark else "#2450d8"))
    app.setPalette(pal)


def open_path(path: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def info(parent, text: str, title: str = APP_NAME) -> None:
    QMessageBox.information(parent, title, text)


# ============================================================== фоновая работа

class Worker(QThread):
    log = Signal(str)
    progress = Signal(int, int)
    done = Signal(object)
    failed = Signal(str)

    _alive: set = set()     # держим потоки, пока не закончатся (окно могут закрыть раньше)

    def __init__(self, fn: Callable[..., Any], *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.cancel_event = threading.Event()
        Worker._alive.add(self)
        self.finished.connect(lambda: Worker._alive.discard(self))

    def run(self):
        try:
            self.done.emit(self.fn(*self.args, **self.kwargs))
        except Cancelled:
            self.failed.emit("Остановлено.")
        except UserError as e:
            self.failed.emit(str(e))
        except Exception as e:  # noqa
            self.failed.emit(f"Ошибка: {e}\n\n{traceback.format_exc()[-1500:]}")


def make_ctx(worker: Worker, files, params, outdir) -> RunContext:
    return RunContext(files=list(files), params=dict(params), outdir=outdir,
                      log=worker.log.emit, progress_cb=worker.progress.emit, cancel_event=worker.cancel_event)


def output_dir_setting() -> str | None:
    if get_setting("output_mode") == "folder" and get_setting("output_folder"):
        return get_setting("output_folder")
    return None


# ============================================================== список файлов с перетаскиванием

class FileList(QListWidget):
    changed = Signal()

    def __init__(self, accept: Callable[[str], bool] = lambda p: True):
        super().__init__()
        self.accept_fn = accept
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.model().rowsMoved.connect(lambda *a: self.changed.emit())
        self.setMinimumHeight(120)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            self.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
            e.acceptProposedAction()
        else:
            super().dropEvent(e)

    def add_paths(self, paths: list[str]) -> list[str]:
        existing = set(self.paths())
        skipped = []
        for p in paths:
            pp = Path(p)
            if pp.is_dir():
                self.add_paths([str(x) for x in sorted(pp.iterdir()) if x.is_file()])
                continue
            if not pp.is_file() or str(pp) in existing:
                continue
            if not self.accept_fn(str(pp)):
                skipped.append(pp.name)
                continue
            it = QListWidgetItem(f"{pp.name}    —  {pp.parent}")
            it.setData(Qt.UserRole, str(pp))
            it.setToolTip(str(pp))
            self.addItem(it)
            existing.add(str(pp))
        self.changed.emit()
        return skipped

    def paths(self) -> list[str]:
        return [self.item(i).data(Qt.UserRole) for i in range(self.count())]

    def set_order(self, order: list[int]) -> None:
        ps = self.paths()
        new = [ps[i - 1] for i in order if 1 <= i <= len(ps)]
        new += [p for p in ps if p not in new]
        self.clear()
        self.add_paths(new)

    def remove_selected(self):
        for it in self.selectedItems():
            self.takeItem(self.row(it))
        self.changed.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Delete:
            self.remove_selected()
        else:
            super().keyPressEvent(e)


# ============================================================== форма параметров

class ParamForm(QWidget):
    def __init__(self, params: list[Param]):
        super().__init__()
        self.params = params
        self.widgets: dict[str, QWidget] = {}
        lay = QFormLayout(self)
        lay.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for p in params:
            if p.kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(p.default))
            elif p.kind == "choice":
                w = QComboBox()
                w.addItems([str(c) for c in p.choices])
                if p.default in p.choices:
                    w.setCurrentText(str(p.default))
            elif p.kind == "int":
                w = QSpinBox()
                w.setRange(-100000, 100000)
                w.setValue(int(p.default or 0))
            elif p.kind == "multiline":
                w = QPlainTextEdit(str(p.default or ""))
                w.setFixedHeight(80)
            else:
                w = QLineEdit(str(p.default or ""))
                if p.kind == "password":
                    w.setEchoMode(QLineEdit.Password)
                if p.kind == "pages":
                    w.setPlaceholderText("все страницы")
            if p.help:
                w.setToolTip(p.help)
            self.widgets[p.key] = w
            label = QLabel(p.label + ":")
            if p.help:
                label.setToolTip(p.help)
            lay.addRow(label, w)

    def values(self) -> dict[str, Any]:
        out = {}
        for p in self.params:
            w = self.widgets[p.key]
            if isinstance(w, QCheckBox):
                out[p.key] = w.isChecked()
            elif isinstance(w, QComboBox):
                out[p.key] = w.currentText()
            elif isinstance(w, QSpinBox):
                out[p.key] = w.value()
            elif isinstance(w, QPlainTextEdit):
                out[p.key] = w.toPlainText()
            else:
                out[p.key] = w.text()
        return out

    def set_values(self, vals: dict[str, Any]) -> None:
        for k, v in vals.items():
            w = self.widgets.get(k)
            if w is None:
                continue
            if isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            elif isinstance(w, QComboBox):
                w.setCurrentText(str(v))
            elif isinstance(w, QSpinBox):
                w.setValue(int(v))
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText(str(v))
            else:
                w.setText(str(v))


# ============================================================== строка ИИ

class AIBar(QFrame):
    submitted = Signal(str)

    def __init__(self, placeholder: str):
        super().__init__()
        self.setObjectName("aibox")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        top = QHBoxLayout()
        lbl = QLabel("✨ ИИ")
        lbl.setStyleSheet("font-weight:600; background: transparent;")
        top.addWidget(lbl)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.returnPressed.connect(self._go)
        top.addWidget(self.edit, 1)
        self.btn = QPushButton("Сделать")
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(self._go)
        top.addWidget(self.btn)
        lay.addLayout(top)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("background: transparent;")
        lay.addWidget(self.status)
        self.status.hide()

    def _go(self):
        t = self.edit.text().strip()
        if t:
            self.submitted.emit(t)

    def busy(self, on: bool, text: str = ""):
        self.btn.setEnabled(not on)
        self.edit.setEnabled(not on)
        self.say(text or ("ИИ думает…" if on else ""))

    def say(self, text: str):
        self.status.setText(text)
        self.status.setVisible(bool(text))


# ============================================================== окно инструмента

class ToolWindow(QMainWindow):
    def __init__(self, tool: Tool, files: list[str] | None = None, app_main: "MainWindow | None" = None):
        super().__init__()
        self.tool = tool
        self.main = app_main
        self.worker: Worker | None = None
        self.outputs: list[str] = []
        self.setWindowTitle(f"{tool.emoji} {tool.title} — {APP_NAME}")
        self.resize(820, 760)

        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        from .fx import AnimIcon, tile_colors
        head = QHBoxLayout()
        idx = list(TOOLS).index(tool.tid) if tool.tid in TOOLS else 0
        head.addWidget(AnimIcon(tool.tid, tool.group, tool.emoji, 72, colors=tile_colors(idx)))
        hcol = QVBoxLayout()
        h = QLabel(tool.title)
        h.setObjectName("h1")
        hcol.addWidget(h)
        d = QLabel(tool.desc)
        d.setObjectName("muted")
        d.setWordWrap(True)
        hcol.addWidget(d)
        head.addLayout(hcol, 1)
        lay.addLayout(head)

        self.aibar = AIBar("Напиши, что сделать, например: «склей в один, страницы 1-3, поставь пароль 1234»")
        self.aibar.submitted.connect(self.ask_ai)
        lay.addWidget(self.aibar)

        # файлы
        fl_head = QHBoxLayout()
        t = QLabel("Файлы" + ("" if tool.inputs == "*" else f"  ({tool.inputs})"))
        t.setObjectName("h2")
        fl_head.addWidget(t)
        fl_head.addStretch(1)
        for text, fn in (("➕ Добавить", self.add_files), ("📁 Папку", self.add_folder),
                         ("▲", lambda: self.move(-1)), ("▼", lambda: self.move(1)),
                         ("✕ Убрать", lambda: self.files.remove_selected()), ("Очистить", lambda: self.files.clear())):
            b = QPushButton(text)
            b.clicked.connect(fn)
            fl_head.addWidget(b)
        lay.addLayout(fl_head)
        self.files = FileList(tool.accepts)
        hint = QLabel("Перетащи файлы сюда мышкой. Порядок меняется перетаскиванием внутри списка.")
        hint.setObjectName("muted")
        lay.addWidget(self.files, 2)
        lay.addWidget(hint)

        # параметры
        self.form = ParamForm(tool.params)
        if tool.params:
            pt = QLabel("Настройки")
            pt.setObjectName("h2")
            lay.addWidget(pt)
            lay.addWidget(self.form)

        # куда сохранять
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("Сохранять в:"))
        self.out_edit = QLineEdit(output_dir_setting() or "")
        self.out_edit.setPlaceholderText("рядом с исходным файлом")
        out_row.addWidget(self.out_edit, 1)
        b = QPushButton("Выбрать…")
        b.clicked.connect(self.pick_out)
        out_row.addWidget(b)
        lay.addLayout(out_row)

        # запуск
        run_row = QHBoxLayout()
        self.run_btn = QPushButton("▶  Запустить")
        self.run_btn.setObjectName("primary")
        self.run_btn.setMinimumHeight(38)
        self.run_btn.clicked.connect(self.run_tool)
        run_row.addWidget(self.run_btn, 2)
        self.stop_btn = QPushButton("■ Стоп")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        run_row.addWidget(self.stop_btn)
        self.open_btn = QPushButton("📂 Открыть результат")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self.open_result)
        run_row.addWidget(self.open_btn)
        lay.addLayout(run_row)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        lay.addWidget(self.bar)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(5000)
        self.logbox.setMinimumHeight(110)
        lay.addWidget(self.logbox, 1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(root)
        self.setCentralWidget(sc)
        self.setAcceptDrops(True)
        if files:
            skipped = self.files.add_paths(files)
            if skipped:
                self.log("Пропустил (не подходят этому инструменту): " + ", ".join(skipped))

    # ----- перетаскивание на всё окно
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.files.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    # ----- действия
    def log(self, msg: str):
        self.logbox.appendPlainText(msg)

    def add_files(self):
        flt = "Все файлы (*)" if self.tool.inputs == "*" else \
            "Подходящие (" + " ".join("*" + e for e in self.tool.inputs.split()) + ");;Все файлы (*)"
        paths, _ = QFileDialog.getOpenFileNames(self, "Выбрать файлы", "", flt)
        self.files.add_paths(paths)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Выбрать папку")
        if d:
            self.files.add_paths([d])

    def move(self, delta: int):
        row = self.files.currentRow()
        if row < 0:
            return
        new = row + delta
        if 0 <= new < self.files.count():
            it = self.files.takeItem(row)
            self.files.insertItem(new, it)
            self.files.setCurrentRow(new)

    def pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "Куда сохранять")
        if d:
            self.out_edit.setText(d)

    def run_tool(self):
        files = self.files.paths()
        if self.tool.needs_files and not files:
            info(self, "Сначала добавь файлы: перетащи их в список или нажми «Добавить».")
            return
        params = self.form.values()
        outdir = self.out_edit.text().strip() or None
        self.bar.setValue(0)
        self.log(f"▶ {self.tool.title}: {len(files)} файл(ов)")
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        w = Worker(lambda: None)
        ctx = make_ctx(w, files, params, outdir)
        w.fn = lambda: self.tool.run(ctx)
        w.log.connect(self.log)
        w.progress.connect(lambda i, n: (self.bar.setMaximum(max(n, 1)), self.bar.setValue(i)))
        w.done.connect(lambda outs: self.finished(outs, files))
        w.failed.connect(self.on_fail)
        self.worker = w
        w.start()

    def stop(self):
        if self.worker:
            self.worker.cancel_event.set()

    def finished(self, outs, files):
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.bar.setMaximum(1)
        self.bar.setValue(1)
        outs = outs or []
        self.outputs = outs
        self.open_btn.setEnabled(bool(outs))
        push_recent("recent_files", files)
        if outs:
            push_recent("recent_outputs", outs)
            self.log(f"✔ Готово. Результатов: {len(outs)}")
            for o in outs[:20]:
                self.log("   " + o)
        else:
            self.log("✔ Готово.")
        if self.main:
            self.main.refresh_recent()
            if outs:
                self.main.toast(f"✔ {self.tool.title}: готово, файлов {len(outs)}")

    def on_fail(self, msg: str):
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.log("✖ " + msg)
        QMessageBox.warning(self, self.tool.title, msg.split("\n\n")[0])

    def open_result(self):
        if not self.outputs:
            return
        p = Path(self.outputs[-1])
        open_path(str(p if len(self.outputs) == 1 else p.parent))

    # ----- ИИ
    def ask_ai(self, text: str):
        if not ai.is_configured():
            from . import router
            params = router.guess_params(self.tool, text)
            if params:
                self.form.set_values(coerce_params(self.tool, {**self.form.values(), **params}))
                self.aibar.say("ИИ не настроен, но я понял часть просьбы и выставил: "
                               + ", ".join(f"{k} = {v}" for k, v in params.items()))
            else:
                self.aibar.say("ИИ не настроен: нажми ⚙ Настройки в главном окне и выбери «Встроенный ИИ».")
            return
        self.aibar.busy(True)
        files, current = self.files.paths(), self.form.values()
        w = Worker(ai.plan_for_tool, self.tool, files, text, current)
        w.done.connect(self.ai_done)
        w.failed.connect(lambda m: (self.aibar.busy(False), self.aibar.say("✖ " + m.split("\n\n")[0])))
        self._ai_worker = w
        w.start()

    def ai_done(self, res: dict):
        self.aibar.busy(False)
        if "answer" in res:
            self.aibar.say(str(res["answer"]))
            return
        if res.get("switch_tool") in TOOLS and self.main:
            self.aibar.say(res.get("say", "") + "  → открываю подходящий инструмент")
            win = self.main.open_tool(res["switch_tool"], self.files.paths())
            if win:
                win.aibar.edit.setText(self.aibar.edit.text())
                win.ask_ai(self.aibar.edit.text())
            return
        params = coerce_params(self.tool, {**self.form.values(), **(res.get("params") or {})})
        self.form.set_values(params)
        if res.get("order"):
            try:
                self.files.set_order([int(x) for x in res["order"]])
            except Exception:
                pass
        self.aibar.say("✔ " + str(res.get("say", "Настройки выставлены.")))
        if res.get("run", True) and get_setting("ai_autorun", True):
            self.run_tool()


# ============================================================== чат с ИИ

class ChatWindow(QMainWindow):
    def __init__(self, files: list[str] | None = None):
        super().__init__()
        self.setWindowTitle(f"💬 Чат с ИИ по файлам — {APP_NAME}")
        self.resize(900, 760)
        self.history: list[dict] = []
        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        h = QLabel("💬 Чат с ИИ по файлам")
        h.setObjectName("h1")
        top.addWidget(h)
        top.addStretch(1)
        for text, fn in (("➕ Файлы", self.add_files), ("Очистить чат", self.clear_chat),
                         ("💾 Ответ в Word", lambda: self.save_last("docx")), ("💾 В TXT", lambda: self.save_last("txt"))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
        lay.addLayout(top)
        split = QSplitter(Qt.Vertical)
        self.files = FileList()
        self.files.setMaximumHeight(140)
        split.addWidget(self.files)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        split.addWidget(self.view)
        split.setSizes([100, 600])
        lay.addWidget(split, 1)
        row = QHBoxLayout()
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("Спроси что угодно по файлам: «о чём договор?», «переведи на английский», «найди ошибки»… (Ctrl+Enter — отправить)")
        self.edit.setFixedHeight(80)
        row.addWidget(self.edit, 1)
        self.send_btn = QPushButton("Отправить")
        self.send_btn.setObjectName("primary")
        self.send_btn.setMinimumHeight(60)
        self.send_btn.clicked.connect(self.send)
        row.addWidget(self.send_btn)
        lay.addLayout(row)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.send)
        self.setCentralWidget(root)
        self.last_answer = ""
        self._ctx_cache: dict[str, str] = {}
        if files:
            self.files.add_paths(files)
        self.view.setHtml("<p style='color:#8a90a0'>Добавь файлы (перетащи сюда) и задай вопрос. "
                          "ИИ прочитает текст Word, PDF, Excel, PowerPoint и TXT.</p>")

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Файлы для чата")
        self.files.add_paths(paths)

    def clear_chat(self):
        self.history.clear()
        self.view.clear()

    def _context(self) -> str:
        from .textio import extract_text
        parts = []
        for f in self.files.paths():
            if f not in self._ctx_cache:
                try:
                    self._ctx_cache[f] = extract_text(f, limit=80000)
                except Exception as e:
                    self._ctx_cache[f] = f"(не удалось прочитать: {e})"
            parts.append(f"=== Файл «{Path(f).name}» ===\n{self._ctx_cache[f]}")
        return "\n\n".join(parts)

    def _append(self, who: str, text: str):
        import html as h
        color = "#6a90ff" if who == "Ты" else "#3ccf91"
        body = h.escape(text).replace("\n", "<br>")
        self.view.append(f"<p><b style='color:{color}'>{who}:</b><br>{body}</p>")

    def send(self):
        q = self.edit.toPlainText().strip()
        if not q:
            return
        if not ai.is_configured():
            info(self, "ИИ не настроен: открой ⚙ Настройки в главном окне и выбери «Встроенный ИИ».")
            return
        self.edit.clear()
        self._append("Ты", q)
        self.send_btn.setEnabled(False)
        self.send_btn.setText("…")

        def job():
            ctxt = self._context()
            system = ("Ты помощник по документам в программе Office Studio. Отвечай по-русски, если не просят иначе. "
                      + (f"Вот содержимое файлов пользователя:\n\n{ctxt}" if ctxt else ""))
            msgs = self.history + [{"role": "user", "content": q}]
            return ai.chat(msgs, system=system)

        w = Worker(job)
        w.done.connect(lambda ans: self._answer(q, ans))
        w.failed.connect(self._fail)
        self._w = w
        w.start()

    def _answer(self, q: str, ans: str):
        self.history += [{"role": "user", "content": q}, {"role": "assistant", "content": ans}]
        self.last_answer = ans
        self._append("ИИ", ans)
        self.send_btn.setEnabled(True)
        self.send_btn.setText("Отправить")

    def _fail(self, msg: str):
        self._append("Ошибка", msg.split("\n\n")[0])
        self.send_btn.setEnabled(True)
        self.send_btn.setText("Отправить")

    def save_last(self, kind: str):
        if not self.last_answer:
            info(self, "Пока нет ответа, который можно сохранить.")
            return
        ext = ".docx" if kind == "docx" else ".txt"
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить ответ", str(Path.home() / f"Ответ ИИ{ext}"),
                                              f"*{ext}")
        if not path:
            return
        from .tools_ai import save_text_result
        ctx = RunContext(files=[], params={}, outdir=str(Path(path).parent))
        out = save_text_result(self.last_answer, ctx, path, "", "Word" if kind == "docx" else "TXT")
        if out and Path(out) != Path(path):
            Path(out).replace(path)
        open_path(path)


# ============================================================== окно цепочки ИИ (главное меню)

class ChainWindow(QMainWindow):
    def __init__(self, plan: dict, files: list[str], main: "MainWindow"):
        super().__init__()
        self.main = main
        self.setWindowTitle(f"✨ ИИ выполняет — {APP_NAME}")
        self.resize(760, 560)
        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(16, 12, 16, 12)
        h = QLabel("✨ " + str(plan.get("say", "Выполняю")))
        h.setObjectName("h2")
        h.setWordWrap(True)
        lay.addWidget(h)
        steps_txt = "\n".join(f"{i}. {TOOLS[s['tool']].title}  {s.get('params') or ''}"
                              for i, s in enumerate(plan.get("steps", []), 1) if s.get("tool") in TOOLS)
        lbl = QLabel(steps_txt)
        lbl.setObjectName("muted")
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        lay.addWidget(self.logbox, 1)
        row = QHBoxLayout()
        self.stop_btn = QPushButton("■ Стоп")
        row.addWidget(self.stop_btn)
        row.addStretch(1)
        self.open_btn = QPushButton("📂 Открыть результат")
        self.open_btn.setEnabled(False)
        row.addWidget(self.open_btn)
        lay.addLayout(row)
        self.setCentralWidget(root)
        self.outputs: list[str] = []
        self.open_btn.clicked.connect(lambda: open_path(self.outputs[-1] if len(self.outputs) == 1
                                                        else str(Path(self.outputs[-1]).parent)))
        w = Worker(lambda: None)
        w.fn = lambda: self._run(plan, files, w)
        w.log.connect(self.logbox.appendPlainText)
        w.progress.connect(lambda i, n: (self.bar.setMaximum(max(n, 1)), self.bar.setValue(i)))
        w.done.connect(self._done)
        w.failed.connect(lambda m: (self.logbox.appendPlainText("✖ " + m), self.stop_btn.setEnabled(False)))
        self.stop_btn.clicked.connect(w.cancel_event.set)
        self.worker = w
        w.start()

    @staticmethod
    def _run(plan: dict, files: list[str], w: Worker) -> list[str]:
        prev: list[str] = []
        all_out: list[str] = []
        consumed: set[str] = set()
        steps = [s for s in plan.get("steps", []) if s.get("tool") in TOOLS]
        if not steps:
            raise UserError("ИИ не нашёл подходящих инструментов.")
        for i, s in enumerate(steps, 1):
            tool = TOOLS[s["tool"]]
            src = s.get("files", "input" if i == 1 else "prev")
            use = files if src == "input" else prev if src == "prev" else files + all_out
            use = [f for f in use if tool.accepts(f)] if tool.inputs != "*" else use
            if tool.needs_files and not use:
                raise UserError(f"Шаг {i} ({tool.title}): нет подходящих файлов.")
            params = coerce_params(tool, s.get("params") or {})
            w.log.emit(f"▶ Шаг {i}/{len(steps)}: {tool.title}")
            ctx = make_ctx(w, use, params, output_dir_setting())
            if src == "prev" and i > 1:
                consumed.update(use)
            prev = tool.run(ctx) or []
            all_out += prev
        # промежуточные файлы, которые ушли в следующий шаг, убираем — остаётся итог
        final = []
        for f in all_out:
            if f in consumed and f not in prev:
                try:
                    Path(f).unlink()
                    continue
                except Exception:
                    pass
            final.append(f)
        return final

    def _done(self, outs):
        self.outputs = outs or []
        self.stop_btn.setEnabled(False)
        self.bar.setMaximum(1)
        self.bar.setValue(1)
        self.open_btn.setEnabled(bool(self.outputs))
        self.logbox.appendPlainText(f"✔ Всё готово. Файлов: {len(self.outputs)}")
        for o in self.outputs[:30]:
            self.logbox.appendPlainText("   " + o)
        if self.outputs:
            push_recent("recent_outputs", self.outputs)
            self.main.refresh_recent()


# ============================================================== настройки

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.resize(620, 520)
        lay = QVBoxLayout(self)
        h = QLabel("⚙ Настройки")
        h.setObjectName("h1")
        lay.addWidget(h)
        form = QFormLayout()
        self.prov = QComboBox()
        for p in ai.PROVIDERS.values():
            self.prov.addItem(p.title, p.pid)
        self.prov.setCurrentIndex(max(0, self.prov.findData(ai.current_pid())))
        form.addRow("ИИ:", self.prov)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        form.addRow("Ключ API:", self.key)
        self.key_link = QLabel()
        self.key_link.setOpenExternalLinks(True)
        form.addRow("", self.key_link)
        mrow = QHBoxLayout()
        self.model = QComboBox()
        self.model.setEditable(True)
        mrow.addWidget(self.model, 1)
        self.load_btn = QPushButton("Загрузить список")
        self.load_btn.clicked.connect(self.load_models)
        mrow.addWidget(self.load_btn)
        form.addRow("Модель:", mrow)
        self.base = QLineEdit()
        form.addRow("Адрес сервера:", self.base)
        trow = QHBoxLayout()
        tb = QPushButton("Проверить ИИ")
        tb.clicked.connect(self.test_ai)
        trow.addWidget(tb)
        self.test_lbl = QLabel("")
        self.test_lbl.setWordWrap(True)
        trow.addWidget(self.test_lbl, 1)
        form.addRow("", trow)
        self.autorun = QCheckBox("ИИ сразу запускает инструмент после настройки")
        self.autorun.setChecked(get_setting("ai_autorun", True))
        form.addRow("", self.autorun)
        self.fallback = QCheckBox("Если облачный ИИ недоступен — сразу отвечает встроенный")
        self.fallback.setChecked(get_setting("ai_fallback_builtin", True))
        from . import localai
        self.fallback.setVisible(localai.has_bundled())
        form.addRow("", self.fallback)

        self.theme = QComboBox()
        self.theme.addItem("Тёмная", "dark")
        self.theme.addItem("Светлая", "light")
        self.theme.setCurrentIndex(0 if get_setting("theme") == "dark" else 1)
        form.addRow("Тема:", self.theme)
        self.engine = QComboBox()
        for t, v in (("Авто: MS Office, если есть, иначе LibreOffice", "auto"),
                     ("Только MS Office", "msoffice"), ("Только LibreOffice", "libreoffice")):
            self.engine.addItem(t, v)
        self.engine.setCurrentIndex(max(0, self.engine.findData(get_setting("office_engine", "auto"))))
        form.addRow("Перевод Word/Excel в PDF:", self.engine)
        srow = QHBoxLayout()
        self.soffice = QLineEdit(get_setting("soffice_path", ""))
        self.soffice.setPlaceholderText("найдётся сам")
        srow.addWidget(self.soffice, 1)
        sb = QPushButton("…")
        sb.clicked.connect(lambda: self.soffice.setText(QFileDialog.getOpenFileName(self, "soffice.exe")[0]
                                                        or self.soffice.text()))
        srow.addWidget(sb)
        form.addRow("LibreOffice:", srow)
        from .office_engine import engine_status
        es = QLabel(engine_status() + ".  <a href='https://www.libreoffice.org/download/download/'>Скачать LibreOffice</a>")
        es.setOpenExternalLinks(True)
        es.setObjectName("muted")
        form.addRow("", es)
        orow = QHBoxLayout()
        self.outdir = QLineEdit(get_setting("output_folder", "") if get_setting("output_mode") == "folder" else "")
        self.outdir.setPlaceholderText("рядом с исходным файлом")
        orow.addWidget(self.outdir, 1)
        ob = QPushButton("…")
        ob.clicked.connect(lambda: self.outdir.setText(QFileDialog.getExistingDirectory(self) or self.outdir.text()))
        orow.addWidget(ob)
        form.addRow("Папка для результатов:", orow)
        lay.addLayout(form)
        pl = QLabel(f"Плагины: положи .py файлы в <a href='{QUrl.fromLocalFile(str(plugins_dir())).toString()}'>"
                    f"{plugins_dir()}</a> и перезапусти программу.")
        pl.setOpenExternalLinks(True)
        pl.setWordWrap(True)
        pl.setObjectName("muted")
        lay.addWidget(pl)
        lay.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Сохранить")
        bb.button(QDialogButtonBox.Cancel).setText("Отмена")
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._keys = dict(get_setting("ai_keys", {}) or {})
        self._models = dict(get_setting("ai_models", {}) or {})
        self._bases = dict(get_setting("ai_base_urls", {}) or {})
        self._cur = None
        self.prov.currentIndexChanged.connect(self._prov_changed)
        self._prov_changed()

    def _stash(self):
        if self._cur:
            self._keys[self._cur] = self.key.text().strip()
            self._models[self._cur] = self.model.currentText().strip()
            self._bases[self._cur] = self.base.text().strip()

    def _prov_changed(self):
        self._stash()
        pid = self.prov.currentData()
        p = ai.PROVIDERS[pid]
        self._cur = pid
        self.key.setText(self._keys.get(pid, ""))
        self.key.setEnabled(True)
        self.key.setPlaceholderText("не нужен" if not p.needs_key else "вставь ключ")
        self.model.clear()
        self.model.addItem(self._models.get(pid) or p.default_model)
        self.base.setText(self._bases.get(pid) or p.base_url)
        self.key_link.setText(f"<a href='{p.key_url}'>Где взять ключ или программу</a>" if p.key_url else "")
        builtin = pid == "builtin"
        for wdg in (self.key, self.model, self.base, self.load_btn):
            wdg.setEnabled(not builtin)
        if builtin:
            from . import localai
            self.key.setText("")
            self.model.clear()
            self.model.addItem(localai.bundled_model() or "не найден в папке программы")
            self.base.setText("внутри программы")
            where = localai.gpu_info()
            self.key_link.setText("Работает на этом компьютере, без интернета и ключей."
                                  + (f" Сейчас модель {where}." if where else ""))

    def load_models(self):
        self._stash()
        pid = self._cur
        try:
            ms = ai.list_models(pid, self._keys.get(pid, ""), self._bases.get(pid, ""))
            cur = self.model.currentText()
            self.model.clear()
            self.model.addItems(ms)
            self.model.setCurrentText(cur if cur in ms else (ms[0] if ms else cur))
            self.test_lbl.setText(f"Моделей: {len(ms)}")
        except Exception as e:
            self.test_lbl.setText("✖ " + str(e)[:200])

    def test_ai(self):
        self._stash()
        self._apply()
        pid = self.prov.currentData()
        self.test_lbl.setText("Проверяю… (встроенный ИИ при первом запуске загружается до минуты)"
                              if pid == "builtin" else "Проверяю…")
        w = Worker(lambda: ai.chat([{"role": "user", "content": "Ответь одним словом по-русски: работает?"}],
                                   max_tokens=60, pid=pid, fallback=False))
        w.done.connect(lambda ans: self.test_lbl.setText("✔ ИИ отвечает: " + str(ans).strip()[:80]))
        w.failed.connect(lambda m: self.test_lbl.setText("✖ " + m[:300]))
        self._test_w = w
        w.start()

    def _apply(self):
        set_setting("ai_provider", self.prov.currentData())
        set_setting("ai_keys", self._keys)
        set_setting("ai_models", self._models)
        set_setting("ai_base_urls", self._bases)

    def save(self):
        self._stash()
        self._apply()
        set_setting("ai_autorun", self.autorun.isChecked())
        set_setting("ai_fallback_builtin", self.fallback.isChecked())
        set_setting("theme", self.theme.currentData())
        set_setting("office_engine", self.engine.currentData())
        set_setting("soffice_path", self.soffice.text().strip())
        od = self.outdir.text().strip()
        set_setting("output_mode", "folder" if od else "same")
        set_setting("output_folder", od)
        apply_theme(QApplication.instance())
        self.accept()


# ============================================================== раскладка «поток» (плитки переносятся как на сайте)

from PySide6.QtWidgets import QLayout
from PySide6.QtCore import QPoint, QRect, QSize


class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing: int = 14):
        super().__init__(parent)
        self.items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self.items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _do(self, rect, test):
        x, y, line_h = rect.x(), rect.y(), 0
        sp = self.spacing()
        for it in self.items:
            hint = it.sizeHint()
            nx = x + hint.width() + sp
            if nx - sp > rect.right() + 1 and line_h > 0:
                x, y = rect.x(), y + line_h + sp
                nx = x + hint.width() + sp
                line_h = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x = nx
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()


def clear_layout(lay):
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()


# ============================================================== палитра команд (Ctrl+K)

class CommandPalette(QDialog):
    def __init__(self, main: "MainWindow"):
        super().__init__(main, Qt.FramelessWindowHint | Qt.Dialog)
        self.main = main
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(640, 460)
        box = QFrame(self)
        box.setObjectName("palette")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 14, 14, 14)
        self.edit = QLineEdit()
        self.edit.setObjectName("paletteEdit")
        self.edit.setPlaceholderText("Найди функцию или напиши просьбу для ИИ…   (Esc — закрыть)")
        self.edit.textChanged.connect(self.fill)
        self.edit.returnPressed.connect(self.go)
        lay.addWidget(self.edit)
        self.lst = QListWidget()
        self.lst.setObjectName("paletteList")
        self.lst.itemActivated.connect(lambda it: self.go())
        lay.addWidget(self.lst, 1)
        hint = QLabel("↑↓ выбрать · Enter открыть · пиши обычными словами — ИИ поймёт")
        hint.setObjectName("muted")
        lay.addWidget(hint)
        self.edit.installEventFilter(self)
        self.fill("")
        g = main.geometry()
        self.move(g.center().x() - self.width() // 2, g.top() + 110)

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.edit and e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Down, Qt.Key_Up):
            r = self.lst.currentRow() + (1 if e.key() == Qt.Key_Down else -1)
            self.lst.setCurrentRow(max(0, min(self.lst.count() - 1, r)))
            return True
        return super().eventFilter(obj, e)

    def fill(self, text: str):
        self.lst.clear()
        q = text.strip()
        if q:
            it = QListWidgetItem(f"✨  Спросить ИИ: «{q}»")
            it.setData(Qt.UserRole, "__ai__")
            self.lst.addItem(it)
        for t in TOOLS.values():
            if not q or self.main._matches(t, q):
                it = QListWidgetItem(f"{t.emoji}  {t.title}    —  {GROUP_BY_ID[t.group].title if t.group in GROUP_BY_ID else ''}")
                it.setData(Qt.UserRole, t.tid)
                it.setToolTip(t.desc)
                self.lst.addItem(it)
        self.lst.setCurrentRow(1 if q and self.lst.count() > 1 and self.lst.count() < 5 else 0)

    def go(self):
        it = self.lst.currentItem()
        if not it:
            return
        key = it.data(Qt.UserRole)
        self.accept()
        if key == "__ai__":
            self.main.aibar.edit.setText(self.edit.text())
            self.main.ai_global(self.edit.text())
        else:
            self.main.open_tool(key, self.main.ai_files.paths())


# ============================================================== главное окно (как современный сайт)

POPULAR = [("ai_text", "Напиши просьбу обычными словами — ИИ перескажет, переведёт, исправит или напишет документ."),
           ("word_editor", "Свой Word: стили, таблицы, картинки, колонтитулы, PDF. ИИ пишет и правит текст прямо в документе."),
           ("sheet_editor", "Свой Excel: формулы СУММ, ЕСЛИ, ВПР, диаграммы и сводные. ИИ сам считает и строит."),
           ("office_to_pdf", "Word, Excel и PowerPoint в PDF пачкой за пару секунд.")]


class MainWindow(QMainWindow):
    def __init__(self, files: list[str] | None = None):
        super().__init__()
        from .fx import Aurora, GlowFrame, GradientTitle, tile_colors
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1360, 880)
        self.windows: list[QWidget] = []
        self.current_group = "all"
        self.tool_index = {tid: i for i, tid in enumerate(TOOLS)}

        bg = Aurora()
        self.setCentralWidget(bg)
        root = QVBoxLayout(bg)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- верхняя панель
        nav = QFrame()
        nav.setObjectName("nav")
        nl = QHBoxLayout(nav)
        nl.setContentsMargins(26, 12, 26, 12)
        logo = QLabel(f"◆  {APP_NAME}")
        logo.setObjectName("logo")
        nl.addWidget(logo)
        ver = QLabel(f"v{APP_VERSION}")
        ver.setObjectName("pill")
        nl.addWidget(ver)
        nl.addStretch(1)
        self.search = QLineEdit()
        self.search.setObjectName("searchPill")
        self.search.setPlaceholderText("🔎  Поиск функции…        Ctrl+K")
        self.search.setMinimumWidth(380)
        self.search.textChanged.connect(lambda: self.rebuild_tiles())
        nl.addWidget(self.search)
        nl.addStretch(1)
        for text, tip, fn in (("⌘  Команды", "Палитра команд (Ctrl+K)", self.open_palette),
                              ("🌓", "Тёмная / светлая тема", self.toggle_theme),
                              ("⚙  Настройки", "Настройки и ключ ИИ", self.open_settings)):
            b = QPushButton(text)
            b.setObjectName("ghost")
            b.setToolTip(tip)
            b.clicked.connect(fn)
            nl.addWidget(b)
        root.addWidget(nav)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("page")
        self.scroll.setWidgetResizable(True)
        self.scroll.viewport().setAutoFillBackground(False)
        page = QWidget()
        page.setObjectName("pageBody")
        self.scroll.setWidget(page)
        root.addWidget(self.scroll, 1)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(48, 28, 48, 40)
        lay.setSpacing(18)

        # --- герой
        lay.addWidget(GradientTitle("Всё для документов. С ИИ.", 46))
        sub = QLabel("Word, Excel, PDF, презентации и конвертер в одной программе. "
                     "Напиши, что сделать, — остальное программа сделает сама.")
        sub.setObjectName("heroSub")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        stats = QHBoxLayout()
        stats.setSpacing(10)
        from . import localai
        for s in (f"⚡ {len(TOOLS)} функций готово", "✨ ИИ в каждом окне", "🔒 Файлы не покидают компьютер",
                  "📴 Работает без интернета, ИИ тоже" if localai.has_bundled() else "📴 Без интернета всё, кроме ИИ"):
            l = QLabel(s)
            l.setObjectName("statPill")
            stats.addWidget(l)
        stats.addStretch(1)
        lay.addLayout(stats)

        inner = QWidget()
        inner.setObjectName("aiInner")
        il = QVBoxLayout(inner)
        il.setContentsMargins(16, 14, 16, 12)
        self.aibar = AIBar("Что сделать? «эти сканы в один PDF, сожми и поставь пароль 2580» или «перескажи договор в 10 пунктов»")
        self.aibar.setObjectName("aiboxClear")
        self.aibar.submitted.connect(self.ai_global)
        il.addWidget(self.aibar)
        frow = QHBoxLayout()
        self.ai_files = FileList()
        self.ai_files.setObjectName("dropZone")
        self.ai_files.setMinimumHeight(56)
        self.ai_files.setMaximumHeight(76)
        self.ai_files.setToolTip("Перетащи сюда файлы: они попадут в функцию, которую откроешь, или к ИИ")
        frow.addWidget(self.ai_files, 1)
        fcol = QVBoxLayout()
        b1 = QPushButton("＋ Файлы")
        b1.clicked.connect(lambda: self.ai_files.add_paths(QFileDialog.getOpenFileNames(self, "Файлы")[0]))
        b2 = QPushButton("Очистить")
        b2.clicked.connect(self.ai_files.clear)
        fcol.addWidget(b1)
        fcol.addWidget(b2)
        frow.addLayout(fcol)
        il.addLayout(frow)
        dh = QLabel("⤓ Перетащи файлы в любое место окна")
        dh.setObjectName("muted")
        il.addWidget(dh)
        lay.addWidget(GlowFrame(inner))

        # --- популярное (бенто)
        h = QLabel("Популярное")
        h.setObjectName("section")
        lay.addWidget(h)
        bento_host = QWidget()
        self.bento = FlowLayout(bento_host, 14)
        self.big_tiles = []
        for i, (tid, desc) in enumerate(POPULAR):
            t = TOOLS.get(tid)
            if not t:
                continue
            tile = self._make_tile(t, big=True, delay=0.05 * i, desc=desc)
            self.bento.addWidget(tile)
            self.big_tiles.append(tile)
        lay.addWidget(bento_host)

        # --- разделы
        h2 = QLabel("Все функции")
        h2.setObjectName("section")
        lay.addWidget(h2)
        chips_host = QWidget()
        self.chips = FlowLayout(chips_host, 8)
        self.chip_buttons: dict[str, QPushButton] = {}
        for gid, text in [("all", "Все")] + [(g.gid, f"{g.emoji} {g.title}") for g in GROUPS]:
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(gid == "all")
            b.clicked.connect(lambda _=False, gg=gid: self.select_group(gg))
            self.chips.addWidget(b)
            self.chip_buttons[gid] = b
        lay.addWidget(chips_host)
        self.group_title = QLabel("")
        self.group_title.setObjectName("muted")
        lay.addWidget(self.group_title)
        tiles_host = QWidget()
        self.grid = FlowLayout(tiles_host, 14)
        lay.addWidget(tiles_host)

        # --- недавнее
        h3 = QLabel("Недавние результаты")
        h3.setObjectName("section")
        lay.addWidget(h3)
        rec_host = QWidget()
        self.recent_flow = FlowLayout(rec_host, 8)
        lay.addWidget(rec_host)
        lay.addStretch(1)
        foot = QLabel(f"{APP_NAME} {APP_VERSION} · Ctrl+K — палитра команд · перетаскивай файлы прямо в окно")
        foot.setObjectName("muted")
        foot.setAlignment(Qt.AlignCenter)
        lay.addWidget(foot)

        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.open_palette)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self.search.setFocus())
        self.setAcceptDrops(True)
        self.refresh_recent()
        self.rebuild_tiles()
        if files:
            self.ai_files.add_paths(files)
        if not ai.is_configured():
            self.aibar.say("ИИ не подключён: нажми ⚙ Настройки. Функции и так работают, а просьбы я всё равно "
                           "попробую понять сам и открою нужное окно.")
        else:
            self.aibar.say(f"Работает: {ai.provider_title()}. Перетащи файл и напиши, что сделать.")

    # ----- плитки
    def _make_tile(self, t: Tool, big: bool = False, delay: float = 0.0, desc: str = ""):
        from .fx import AnimTile, tile_colors
        g = GROUP_BY_ID.get(t.group)
        tile = AnimTile(t.tid, t.title, g.title if g else "", t.group, t.emoji,
                        colors=tile_colors(self.tool_index.get(t.tid, 0)), big=big, delay=delay, desc=desc or t.desc)
        tile.setToolTip(t.desc)
        tile.clicked.connect(lambda tid=t.tid: self.open_tool(tid, self.ai_files.paths()))
        return tile

    def _soon_tile(self, g, delay: float):
        from .fx import AnimTile, tile_colors
        tile = AnimTile(f"soon_{g.gid}", g.title, f"версия этапа {g.stage}", g.gid, g.emoji, soon=True,
                        colors=tile_colors(g.num * 7), delay=delay)
        tile.setToolTip(g.plan)
        tile.clicked.connect(lambda gg=g: info(self, f"{gg.emoji} {gg.title}\n\n{gg.plan}\n\n"
                                                     f"Появится в версии этапа {gg.stage}.", gg.title))
        return tile

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._fit_big)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._fit_big)

    def _fit_big(self):
        avail = self.scroll.viewport().width() - 96
        per_row = 4 if avail >= 1800 else 2 if avail >= 860 else 1
        w = max(420, (avail - 14 * (per_row - 1)) / per_row - 1)
        for t in getattr(self, "big_tiles", []):
            t.set_width(w)
        self.bento.invalidate()
        n = max(1, int((avail + 14) // 250))
        sw = (avail - 14 * (n - 1)) / n - 1
        for i in range(self.grid.count()):
            wdg = self.grid.itemAt(i).widget()
            if wdg is not None and hasattr(wdg, "set_width"):
                wdg.set_width(sw)
        self.grid.invalidate()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        added = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.ai_files.add_paths(added)
        self.toast(f"Добавлено файлов: {len(added)}. Выбери функцию или напиши ИИ, что сделать.")

    def select_group(self, gid: str):
        self.current_group = gid
        for k, b in self.chip_buttons.items():
            b.setChecked(k == gid)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.rebuild_tiles()

    SYN = {"пдф": "pdf", "ворд": "word", "эксель": "excel", "ексель": "excel", "докс": "docx", "джпг": "jpg",
           "пнг": "png", "поверпоинт": "powerpoint", "презентац": "pptx", "ии": "ии", "аи": "ии", "ai": "ии"}

    def _matches(self, t: Tool, q: str) -> bool:
        g = GROUP_BY_ID.get(t.group)
        hay = f"{t.title} {t.desc} {t.keywords} {g.title if g else ''}".lower()
        for w in q.lower().split():
            alt = next((v for k, v in self.SYN.items() if w.startswith(k)), None)
            if w not in hay and not (alt and alt in hay):
                return False
        return True

    def rebuild_tiles(self, force: bool = True):
        clear_layout(self.grid)
        q = self.search.text().strip()
        gid = self.current_group
        built = {t.group for t in TOOLS.values()}
        if q:
            tools = [t for t in TOOLS.values() if self._matches(t, q)]
            soon = [g for g in GROUPS if g.gid not in built and g.stage > 1
                    and all(w in (g.title + ' ' + g.plan).lower() for w in q.lower().split())]
            self.group_title.setText(f"Найдено: {len(tools)}" + ("" if tools or soon else ". Попробуй другие слова или спроси ИИ"))
        elif gid == "all":
            tools = list(TOOLS.values())
            soon = [g for g in GROUPS if g.gid not in built and g.stage > 1]
            self.group_title.setText(f"Готово: {len(tools)}. Плитки с пометкой «скоро» появятся в следующих версиях.")
        else:
            g = GROUP_BY_ID[gid]
            tools = [t for t in TOOLS.values() if t.group == gid]
            soon = [] if tools or g.stage == 1 else [g]
            self.group_title.setText(g.plan + ("" if tools or g.stage > 1 else "  Уже встроено во всю программу."))
        order = {g.gid: i for i, g in enumerate(GROUPS)}
        tools.sort(key=lambda t: order.get(t.group, 99))
        i = 0
        for t in tools:
            self.grid.addWidget(self._make_tile(t, delay=min(0.6, 0.03 * i)))
            i += 1
        for g in soon:
            self.grid.addWidget(self._soon_tile(g, min(0.6, 0.03 * i)))
            i += 1
        QTimer.singleShot(0, self._fit_big)

    # ----- окна
    def open_tool(self, tid: str, files: list[str] | None = None):
        t = TOOLS.get(tid)
        if not t:
            return None
        files = files or []
        if t.factory is not None:
            w = t.factory(files, self)
        elif t.window == "chat":
            w = ChatWindow(files)
        else:
            w = ToolWindow(t, list(files), self)
        w.show()
        self.windows = [x for x in self.windows if x.isVisible()] + [w]
        return w

    def open_palette(self):
        CommandPalette(self).exec()

    def open_settings(self):
        SettingsDialog(self).exec()
        if ai.is_configured():
            self.aibar.say("")
        self.update()

    def toggle_theme(self):
        set_setting("theme", "light" if get_setting("theme") == "dark" else "dark")
        apply_theme(QApplication.instance())
        for w in QApplication.topLevelWidgets():
            w.update()

    def toast(self, text: str):
        from .fx import Toast
        Toast(self.centralWidget(), text)

    def refresh_recent(self):
        clear_layout(self.recent_flow)
        items = [p for p in get_setting("recent_outputs", [])[:14] if Path(p).exists()]
        if not items:
            l = QLabel("Здесь появятся файлы, которые ты сделаешь.")
            l.setObjectName("muted")
            self.recent_flow.addWidget(l)
        for p in items:
            b = QPushButton(f"📄 {Path(p).name}")
            b.setObjectName("recentChip")
            b.setToolTip(p)
            b.clicked.connect(lambda _=False, pp=p: open_path(pp))
            self.recent_flow.addWidget(b)

    # ----- главный ИИ
    def ai_global(self, text: str):
        files = self.ai_files.paths()
        if not ai.is_configured():
            from . import router
            score, t = router.best(text, files)
            if t is None:
                self.aibar.say("Не понял, какая функция нужна. Скажи иначе или выбери плитку ниже.")
                return
            self._global_done({"steps": [{"tool": t.tid, "params": router.guess_params(t, text), "files": "input"}],
                               "say": f"Открываю «{t.title}». ИИ не подключён, поэтому проверь настройки и нажми "
                                      f"«Запустить»."}, files, text, autorun=False)
            return
        self.aibar.busy(True)
        self.aibar.say("✨ ИИ думает, какая функция нужна…")
        unbuilt = ", ".join(f"{g.title} (этап {g.stage})" for g in GROUPS
                            if not any(t.group == g.gid for t in TOOLS.values()) and g.stage > 1)
        w = Worker(ai.plan_chain, files, text, unbuilt)
        w.done.connect(lambda res: self._global_done(res, files, text))
        w.failed.connect(lambda m: (self.aibar.busy(False), self.aibar.say("✖ " + m.split("\n\n")[0])))
        self._ai_w = w
        w.start()

    def _global_done(self, res: dict, files: list[str], text: str = "", autorun: bool = True):
        """ИИ выбрал функцию: открываем её окно, выставляем настройки и запускаем — всё на глазах у пользователя."""
        self.aibar.busy(False)
        if res.get("answer") and not res.get("steps"):
            self.aibar.say(str(res["answer"]))
            return
        steps = [s for s in res.get("steps", []) if s.get("tool") in TOOLS]
        if not steps:
            self.aibar.say("ИИ не понял, какой инструмент нужен. Попробуй сказать иначе или выбери плитку.")
            return
        say = str(res.get("say", "") or "")
        if len(steps) > 1:
            self.aibar.say("✔ " + say)
            w = ChainWindow({**res, "steps": steps}, files, self)
            w.show()
            self.windows.append(w)
            return
        st = steps[0]
        t = TOOLS[st["tool"]]
        win = self.open_tool(t.tid, files)
        if win is None:
            return
        self.aibar.say(f"✔ {say or 'Открыл «' + t.title + '»'}")
        if isinstance(win, ToolWindow):
            params = coerce_params(t, {**win.form.values(), **(st.get("params") or {})})
            win.form.set_values(params)
            win.aibar.edit.setText(text)
            win.aibar.say("✨ " + (say or "ИИ выставил настройки"))
            win.raise_()
            win.activateWindow()
            ready = (not t.needs_files or win.files.paths())
            if autorun and ready and get_setting("ai_autorun", True):
                QTimer.singleShot(450, win.run_tool)    # пауза, чтобы было видно выставленные настройки
            elif not ready:
                win.aibar.say("Добавь файлы, и я сразу сделаю: «" + text + "»")
            return
        # редакторы (Word, Excel, PDF, презентации, шаблоны): просьбу получает их ИИ-панель
        panel = getattr(win, "ai", None)
        if text and panel is not None and hasattr(panel, "run") and ai.is_configured():
            try:
                panel.edit.setPlainText(text)
            except Exception:
                pass
            QTimer.singleShot(600, lambda: panel.run(text))


# ============================================================== плагины

def load_plugins() -> list[str]:
    """Каждый плагин — .py файл с функцией register(api), где api даёт register_tool, Tool, Param, ..."""
    from . import core
    loaded = []
    api = core
    for f in sorted(plugins_dir().glob("*.py")):
        try:
            spec = importlib.util.spec_from_file_location(f"os_plugin_{f.stem}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)  # type: ignore
            if hasattr(mod, "register"):
                mod.register(api)
            loaded.append(f.name)
        except Exception as e:
            print("Плагин не загрузился:", f, e)
    return loaded


def selftest() -> int:
    """Проверка собранной программы: все модули на месте и базовые операции работают."""
    import tempfile
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan  # noqa: F401
    from .core import RunContext
    import pymupdf
    from docx import Document
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_htmlbox(pymupdf.Rect(50, 50, 500, 300), "<h1>Проверка</h1><p>Текст</p>")
        doc.save(d / "t.pdf")
        Document().save(d / "t.docx")
        for tid, params in (("pdf_to_word", {}), ("pdf_compress", {}), ("pdf_watermark", {"text": "Тест"}),
                            ("pdf_to_excel", {}), ("to_txt", {})):
            t = TOOLS[tid]
            outs = t.run(RunContext([str(d / "t.pdf")], coerce_params(t, params), log=lambda m: None))
            assert outs and all(Path(o).exists() for o in outs), tid
        from pptx import Presentation  # noqa
        import pdfplumber  # noqa
        import mammoth  # noqa
        import cv2  # noqa
        from .editors.formula import Evaluator
        assert Evaluator(lambda s, r, c: 2, None).evaluate("=СУММ(A1:A3)") == 6
        from .tools_office import markdown_to_docx, fill_docx, docx_fields
        app = QApplication.instance() or QApplication([])
        markdown_to_docx("# Тест {{ФИО}}\n\nТекст", str(d / "tpl.docx"))
        assert docx_fields(str(d / "tpl.docx")) == ["ФИО"]
        fill_docx(str(d / "tpl.docx"), str(d / "out.docx"), {"ФИО": "Иванов"})
        from .editors.slides import SlideData, build_pptx
        build_pptx([SlideData("A", "b\nc")], "Синяя", str(d / "s.pptx"))
        # этап 3: распознавание (встроенные языковые файлы), QR, штрихкод, печать
        from PIL import Image, ImageDraw, ImageFont
        from .core import find_font_file
        im = Image.new("RGB", (1400, 300), "white")
        fnt = ImageFont.truetype(find_font_file(), 56)
        ImageDraw.Draw(im).text((40, 100), "Договор поставки 2026", fill="black", font=fnt)
        im.save(d / "scan.png")
        t = TOOLS["ocr"]
        outs = t.run(RunContext([str(d / "scan.png")], coerce_params(t, {"output": "TXT"}), log=lambda m: None))
        txt = Path(outs[0]).read_text("utf-8")
        assert "оговор" in txt, "OCR: " + txt[:80]
        for kind, text in (("QR-код", "https://example.com/тест"), ("Штрихкод EAN-13", "460123456789"),
                           ("Штрихкод Code128", "AB-12")):
            t = TOOLS["qr_make"]
            outs = t.run(RunContext([], coerce_params(t, {"code": kind, "text": text}), outdir=str(d), log=lambda m: None))
            t2 = TOOLS["qr_read"]
            r = t2.run(RunContext(outs[:1], {}, outdir=str(d), log=lambda m: None))
            assert r and text[:5] in Path(r[0]).read_text("utf-8"), "read " + kind
        t = TOOLS["stamp_pages"]
        outs = t.run(RunContext([str(d / "t.pdf")], coerce_params(t, {"what": "Печать", "stamp_round": "ООО ТЕСТ"}),
                                log=lambda m: None))
        assert outs and Path(outs[0]).exists()
        from . import router
        assert router.best("сожми пдф", ["a.pdf"])[1].tid == "pdf_compress"
    return 0


def aitest() -> int:
    """Проверка встроенного ИИ в собранной программе: запуск, ответ по-русски, выбор функций по просьбам."""
    import time as _t
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan  # noqa: F401
    from . import localai
    rep = []
    ok = 0
    try:
        t0 = _t.time()
        localai.ensure_running(300)
        rep.append(f"движок запущен за {_t.time() - t0:.0f} с, модель {localai.bundled_model()}")
        t0 = _t.time()
        ans = ai.chat([{"role": "user", "content": "Ответь одним коротким предложением по-русски: как тебя зовут?"}],
                      pid="builtin", max_tokens=60)
        rep.append(f"ответ за {_t.time() - t0:.0f} с: {ans.strip()[:120]}")
        cases = [("сожми этот файл посильнее", ["отчёт.pdf"], ["pdf_compress"]),
                 ("переведи в пдф", ["договор.docx"], ["office_to_pdf"]),
                 ("склей их в один и поставь пароль 2580", ["1.pdf", "2.pdf"], ["pdf_merge", "pdf_protect"]),
                 ("перескажи кратко, о чём документ", ["договор.docx"], ["ai_text"]),
                 ("распознай текст на фото", ["скан.jpg"], ["ocr"])]
        for req, files, want in cases:
            t0 = _t.time()
            try:
                plan = ai.plan_chain(files, req, "")
                got = [s["tool"] for s in plan.get("steps", [])]
                good = got == want
                ok += good
                rep.append(f"{'✔' if good else '✖'} «{req}» → {got} {[s.get('params') for s in plan.get('steps', [])]} "
                           f"({_t.time() - t0:.0f} с)")
            except Exception as e:
                rep.append(f"✖ «{req}» → ошибка {e}")
    except Exception:
        rep.append(traceback.format_exc())
    finally:
        localai.stop()
    rep.append(f"ИТОГ: {ok} из 5")
    text = "\n".join(rep)
    (Path.home() / "officestudio_aitest.txt").write_text(text, "utf-8")
    return 0 if ok >= 4 else 5


def uitest(shots_dir: str | None) -> int:
    """Открывает главное окно и каждое окно программы, жмёт основные кнопки и закрывает. Для проверки сборки."""
    import tempfile
    import time as _t
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan  # noqa: F401
    errors: list[str] = []
    sys.excepthook = lambda et, ev, tb: errors.append("".join(traceback.format_exception(et, ev, tb)))
    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app)
    shots = Path(shots_dir) if shots_dir else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def pump(sec=0.4):
        end = _t.time() + sec
        while _t.time() < end:
            app.processEvents()
            _t.sleep(0.01)

    work = Path(tempfile.mkdtemp())
    import pymupdf
    from docx import Document
    from openpyxl import Workbook
    d = pymupdf.open()
    d.new_page().insert_htmlbox(pymupdf.Rect(50, 50, 500, 300), "<h1>Проверка</h1><p>Текст</p>")
    d.save(work / "t.pdf")
    doc = Document()
    doc.add_heading("Проверка", 1)
    doc.add_paragraph("Текст")
    doc.save(work / "t.docx")
    wb = Workbook()
    wb.active.append(["Товар", "Цена"])
    wb.active.append(["Хлеб", 2])
    wb.save(work / "t.xlsx")
    samples = {".pdf": str(work / "t.pdf"), ".docx": str(work / "t.docx"), ".xlsx": str(work / "t.xlsx")}
    for theme in ("dark", "light"):
        set_setting("theme", theme)
        apply_theme(app)
        m = MainWindow([samples[".pdf"]])
        m.resize(1360, 880)
        m.show()
        pump(1.5)
        if shots:
            m.grab().save(str(shots / f"main_{theme}.png"))
        m.search.setText("pdf")
        pump(0.3)
        m.search.clear()
        for gid in ("pdf", "convert", "word", "ocr", "all"):
            m.select_group(gid)
            pump(0.1)
        for tid, t in list(TOOLS.items()):
            f = next((v for k, v in samples.items() if t.accepts(v)), None)
            w = m.open_tool(tid, [f] if f else [])
            pump(0.25)
            if shots and theme == "dark":
                w.grab().save(str(shots / f"tool_{tid}.png"))
            if hasattr(w, "ed"):
                w.ed.document().setModified(False)
            if hasattr(w, "modified"):
                w.modified = False
            w.close()
        pal = CommandPalette(m)
        pal.edit.setText("сжать")
        pal.show()
        pump(0.2)
        pal.close()
        s = SettingsDialog(m)
        s.show()
        pump(0.2)
        if shots:
            s.grab().save(str(shots / f"settings_{theme}.png"))
        s.reject()
        m.toast("Проверка уведомления")
        pump(0.5)
        m.close()
        pump(0.2)
    set_setting("theme", "dark")
    if errors:
        (Path.home() / "officestudio_uitest_error.txt").write_text("\n\n".join(errors), "utf-8")
        return 4
    return 0


def main(argv: list[str]) -> int:
    if "--uitest" in argv:
        i = argv.index("--uitest")
        return uitest(argv[i + 1] if len(argv) > i + 1 else None)
    if "--aitest" in argv:
        return aitest()
    if "--selftest" in argv:
        try:
            return selftest()
        except Exception:
            (Path.home() / "officestudio_selftest_error.txt").write_text(traceback.format_exc(), "utf-8")
            return 3
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan  # noqa: F401  (регистрация инструментов)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    icon = resource_dir() / "assets" / "icon.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    apply_theme(app)
    load_plugins()
    files = [a for a in argv[1:] if Path(a).exists()]
    win = MainWindow(files)
    win.show()
    from . import localai
    if ai.current_pid() == "builtin" and localai.has_bundled():
        QTimer.singleShot(1500, localai.warmup)      # модель грузится в фоне, пока человек смотрит на экран
    app.aboutToQuit.connect(localai.stop)
    return app.exec()
