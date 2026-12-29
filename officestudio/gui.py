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
    from . import theme
    dark = theme.is_dark()
    set_setting("theme", "dark" if dark else "light")
    app.setStyleSheet(theme.restyle(DARK if dark else LIGHT))
    pal = app.palette()
    pal.setColor(QPalette.Link, theme.tint(theme.accent(), 0.35) if dark else theme.accent().darker(130))
    app.setPalette(pal)


def open_path(path: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def info(parent, text: str, title: str = APP_NAME) -> None:
    QMessageBox.information(parent, title, text)


IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif"}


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

    def paste(self) -> int:
        """Ctrl+V: файлы из проводника, путь текстом или картинка из буфера (скриншот)."""
        from .plus import clipboard_paths
        ps = clipboard_paths()
        if ps:
            self.add_paths(ps)
        return len(ps)

    def keyPressEvent(self, e):
        from PySide6.QtGui import QKeySequence
        if e.matches(QKeySequence.Paste):
            self.paste()
            return
        if e.key() == Qt.Key_Delete:
            self.remove_selected()
            return
        super().keyPressEvent(e)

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

class MicButton(QPushButton):
    """Кнопка микрофона: пульсирует, пока идёт запись, и показывает громкость."""

    def __init__(self):
        super().__init__("🎤")
        self.setToolTip("Сказать голосом (работает без интернета)")
        self.setFixedWidth(46)
        self.on = False
        self.lvl = 0.0
        self.t = 0.0
        from .fx import ticker
        ticker().tick.connect(self._tick)

    def set_on(self, on: bool):
        self.on = on
        self.update()

    def set_level(self, v: float):
        self.lvl = max(v, self.lvl * 0.7)

    def _tick(self, t):
        if self.on and self.isVisible():
            self.t = t
            self.lvl *= 0.92
            self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.on:
            return
        from PySide6.QtGui import QPainter, QColor, QPen
        import math as _m
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(2, 2, -2, -2)
        a = int(120 + 120 * (0.5 + 0.5 * _m.sin(self.t * 6)))
        p.setPen(QPen(QColor(239, 68, 68, a), 2 + 4 * self.lvl))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 12, 12)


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
        self.mic = MicButton()
        self.mic.clicked.connect(self.toggle_voice)
        top.addWidget(self.mic)
        self.btn = QPushButton("Сделать")
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(self._go)
        top.addWidget(self.btn)
        lay.addLayout(top)
        self.listener = None
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("background: transparent;")
        lay.addWidget(self.status)
        self.status.hide()

    def _go(self):
        t = self.edit.text().strip()
        if t:
            from . import plus
            plus.play("click")
            self.submitted.emit(t)

    def toggle_voice(self):
        """Голосовой ввод: нажал — говоришь — программа сама вписывает и выполняет просьбу."""
        from .voice import Listener
        if self.listener is not None and self.listener.running:
            self.listener.stop()
            return
        if self.listener is None:
            self.listener = Listener(self)
            self.listener.partial.connect(self.edit.setText)
            self.listener.level.connect(self.mic.set_level)
            self.listener.state.connect(self._voice_state)
            self.listener.failed.connect(lambda m: self.say("🎤 " + m))
            self.listener.final.connect(self._voice_final)
        self.say("🎤 Говори… (остановится само после паузы)")
        self.listener.start()

    def _voice_state(self, on: bool):
        self.mic.set_on(on)

    def _voice_final(self, text: str):
        if text:
            self.edit.setText(text)
            self.say("🎤 Понял: «" + text + "»")
            self._go()
        else:
            self.say("🎤 Ничего не расслышал. Попробуй ещё раз, ближе к микрофону.")

    def busy(self, on: bool, text: str = ""):
        self.btn.setEnabled(not on)
        self.edit.setEnabled(not on)
        self.say(text or ("ИИ думает…" if on else ""))

    def say(self, text: str):
        self.status.setText(text)
        self.status.setVisible(bool(text))


def install_paste(win, filelist: "FileList", after=None):
    """Ctrl+V в окне (когда курсор не в поле ввода) добавляет файлы или скриншот из буфера обмена."""
    from PySide6.QtGui import QKeySequence, QShortcut
    sc = QShortcut(QKeySequence.Paste, win)
    sc.setContext(Qt.WindowShortcut)

    def go():
        n = filelist.paste()
        if after:
            after(n)
    sc.activated.connect(go)
    win._paste_shortcut = sc


class PreviewDialog(QDialog):
    """Как получится: «было» и «стало» рядом, размеры файлов, затем — сделать для всех."""

    def __init__(self, parent, src: str, outs: list[str]):
        super().__init__(parent)
        from .core import human_size
        self.setWindowTitle("👁 Предпросмотр")
        self.resize(1000, 720)
        lay = QVBoxLayout(self)
        h = QLabel("👁 Так получится")
        h.setObjectName("h1")
        lay.addWidget(h)
        a = Path(src).stat().st_size if Path(src).exists() else 0
        b = sum(Path(o).stat().st_size for o in outs if Path(o).is_file())
        info_l = QLabel(f"Было: {Path(src).name}, {human_size(a)}   →   стало: {len(outs)} файл(ов), {human_size(b)}"
                        + (f"  ({(b - a) * 100 // max(a, 1):+d}%)" if a > 20000 and len(outs) == 1 else ""))
        info_l.setObjectName("muted")
        lay.addWidget(info_l)
        row = QHBoxLayout()
        row.addWidget(self._view(src, "Было"), 1)
        row.addWidget(self._view(outs[0], "Стало"), 1)
        lay.addLayout(row, 1)
        bb = QHBoxLayout()
        bb.addStretch(1)
        back = QPushButton("Изменить настройки")
        back.clicked.connect(self.reject)
        ok = QPushButton("✔ Сделать для всех файлов")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        bb.addWidget(back)
        bb.addWidget(ok)
        lay.addLayout(bb)

    def _view(self, path: str, title: str) -> QWidget:
        from PySide6.QtGui import QPixmap, QImage
        box = QWidget()
        v = QVBoxLayout(box)
        t = QLabel(f"{title}: {Path(path).name}")
        t.setObjectName("h2")
        v.addWidget(t)
        ext = Path(path).suffix.lower()
        try:
            if ext == ".pdf":
                import pymupdf
                with pymupdf.open(path) as d:
                    if d.needs_pass:
                        raise ValueError("файл под паролем — так и задумано")
                    pix = d[0].get_pixmap(dpi=80)
                    img = QImage.fromData(pix.tobytes("png"))
                    pages = d.page_count
                lab = QLabel()
                lab.setPixmap(QPixmap.fromImage(img).scaled(440, 560, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                lab.setAlignment(Qt.AlignCenter)
                v.addWidget(lab, 1)
                v.addWidget(QLabel(f"Страниц: {pages}"))
            elif ext in IMG_EXT:
                from .tools_scan import open_image
                import io
                im = open_image(path)
                im.thumbnail((900, 900))
                buf = io.BytesIO()
                im.save(buf, "PNG")
                lab = QLabel()
                lab.setPixmap(QPixmap.fromImage(QImage.fromData(buf.getvalue())).scaled(
                    440, 560, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                lab.setAlignment(Qt.AlignCenter)
                v.addWidget(lab, 1)
            else:
                from .textio import extract_text
                tb = QPlainTextEdit(extract_text(path, limit=6000))
                tb.setReadOnly(True)
                v.addWidget(tb, 1)
        except Exception as e:
            note = QLabel(f"Показать нельзя: {e}")
            note.setWordWrap(True)
            v.addWidget(note, 1)
        return box


# ============================================================== окно инструмента

class ToolWindow(QMainWindow):
    def __init__(self, tool: Tool, files: list[str] | None = None, app_main: "MainWindow | None" = None):
        super().__init__()
        if tool.tid == "cloud_save":
            from .tools_print import refresh_cloud_param
            refresh_cloud_param()      # облака, которые стоят на этом компьютере сейчас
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
        for text, fn in (("📂 Выбрать файлы", self.add_files), ("📋 Вставить", self.files.paste) if False else
                         ("📋 Вставить", lambda: self._paste()), ("📁 Папку", self.add_folder),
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
        self.prev_btn = QPushButton("👁 Предпросмотр")
        self.prev_btn.setToolTip("Сделать на первом файле во временную папку и показать, как получится")
        self.prev_btn.clicked.connect(self.preview)
        if tool.tid in ("qr_read", "pdf_info", "ai_text") or not tool.needs_files:
            self.prev_btn.hide()
        run_row.addWidget(self.prev_btn)
        self.stop_btn = QPushButton("■ Стоп")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        run_row.addWidget(self.stop_btn)
        self.queue_btn = QPushButton("➕ В очередь")
        self.queue_btn.setToolTip("Выполнить позже, по очереди с другими заданиями")
        self.queue_btn.clicked.connect(self.to_queue)
        if not tool.needs_files or tool.confirm:
            self.queue_btn.hide()
        run_row.addWidget(self.queue_btn)
        self.open_btn = QPushButton("📂 Открыть результат")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self.open_result)
        run_row.addWidget(self.open_btn)
        from . import share
        self.print_btn = QPushButton("🖨 Печать")
        self.print_btn.setToolTip("Напечатать результат (или выбранные файлы) с выбором принтера")
        self.print_btn.clicked.connect(lambda: share.print_files(self, self._share_files()))
        run_row.addWidget(self.print_btn)
        self.send_btn = QPushButton("📤 Отправить")
        self.send_btn.setToolTip("Результат по почте, в Telegram, WhatsApp, ВКонтакте, Одноклассники")
        self.send_btn.setMenu(share.send_menu(self, self._share_files, self._share_toast))
        run_row.addWidget(self.send_btn)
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
        install_paste(self, self.files)
        self._t_run = 0.0
        self._closing = False

    def _paste(self):
        if not self.files.paste():
            self.log("В буфере обмена нет файлов или картинки. Скопируй файл в проводнике или сделай скриншот.")

    def closeEvent(self, e):
        if self._closing:
            e.accept()
            return
        e.ignore()
        self._closing = True
        from . import plus
        plus.fade_close(self, self.close)

    # ----- предпросмотр
    def preview(self):
        import tempfile
        files = self.files.paths()[:1]
        if not files:
            info(self, "Сначала добавь файл: кнопка «Выбрать файлы», перетаскивание или Ctrl+V.")
            return
        tmp = tempfile.mkdtemp(prefix="officestudio_preview_")
        params = self.form.values()
        self.prev_btn.setEnabled(False)
        self.log("👁 Предпросмотр на файле " + Path(files[0]).name + "…")
        w = Worker(lambda: None)
        ctx = make_ctx(w, files, params, tmp)
        w.fn = lambda: self.tool.run(ctx)
        w.log.connect(self.log)
        w.done.connect(lambda outs: self._preview_done(files, outs or []))
        w.failed.connect(lambda m: (self.prev_btn.setEnabled(True), self.log("✖ " + m.split("\n\n")[0])))
        self._pw = w
        w.start()

    def _preview_done(self, files, outs):
        self.prev_btn.setEnabled(True)
        if not outs:
            self.log("Предпросмотр: результата нет.")
            return
        dlg = PreviewDialog(self, files[0], outs)
        if dlg.exec() == QDialog.Accepted:
            self.run_tool()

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
        if not d:
            return
        subs = [x for x in Path(d).iterdir() if x.is_dir() and not x.name.startswith(".")]
        if subs and QMessageBox.question(self, APP_NAME, f"В папке есть вложенные папки ({len(subs)}). "
                                         f"Брать файлы и из них?") == QMessageBox.Yes:
            files = sorted(str(x) for x in Path(d).rglob("*") if x.is_file() and not x.name.startswith("~$"))
            skipped = self.files.add_paths(files)
            self.log(f"Добавлено из папки с вложенными: {len(files) - len(skipped)}")
        else:
            self.files.add_paths([d])

    def to_queue(self):
        files = self.files.paths()
        if self.tool.needs_files and not files:
            info(self, "Сначала добавь файлы или папку.")
            return
        from .win4 import queue_window
        q = queue_window(self.main)
        q.add_job(self.tool.tid, files, self.form.values(), self.out_edit.text().strip() or None)
        self.log("➕ Задание добавлено в очередь.")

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
        if self.tool.confirm and QMessageBox.question(self, self.tool.title, self.tool.confirm) != QMessageBox.Yes:
            self.log("Отменено.")
            return
        self.bar.setValue(0)
        import time as _time
        self._t_run = _time.time()
        self.log(f"▶ {self.tool.title}: {len(files)} файл(ов)")
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        w = Worker(lambda: None)
        ctx = make_ctx(w, files, params, outdir)
        self._ctx = ctx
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
        try:
            from . import history
            if outs or getattr(self, "_ctx", None) and self._ctx.moves:
                history.record_run(self.tool.tid, self.tool.title, files, outs, getattr(self._ctx, "moves", []))
        except Exception:
            pass
        if outs:
            push_recent("recent_outputs", outs)
            self.log(f"✔ Готово. Результатов: {len(outs)}")
            for o in outs[:20]:
                self.log("   " + o)
        else:
            self.log("✔ Готово.")
        from . import plus
        import time as _time
        plus.record(self.tool.tid, files, outs, _time.time() - self._t_run if self._t_run else 0)
        if outs:
            plus.celebrate(self, f"Готово: файлов {len(outs)}")
        if self.main:
            self.main.refresh_recent()
            if outs:
                self.main.toast(f"✔ {self.tool.title}: готово, файлов {len(outs)}")
        acts, self.post_acts = list(getattr(self, "post_acts", []) or []), []
        if outs and acts:
            from . import share
            QTimer.singleShot(700, lambda: share.after(self, self._share_files(), acts, self._share_toast))

    def on_fail(self, msg: str):
        from . import plus
        plus.play("error")
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.log("✖ " + msg)
        QMessageBox.warning(self, self.tool.title, msg.split("\n\n")[0])

    def _share_files(self) -> list[str]:
        """Что печатать и отправлять: результат, а если его ещё нет — выбранные файлы."""
        outs = [o for o in self.outputs if Path(o).is_file()]
        if not outs:
            for o in self.outputs:
                if Path(o).is_dir():
                    outs += [str(x) for x in sorted(Path(o).iterdir()) if x.is_file()]
        return outs or [f for f in self.files.paths() if Path(f).is_file()]

    def _share_toast(self, text: str):
        self.log(text)
        if self.main:
            self.main.toast(text)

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
        from . import share
        pb = QPushButton("🖨 Печать")
        pb.setToolTip("Напечатать весь разговор с выбором принтера")
        pb.clicked.connect(self.print_chat)
        top.addWidget(pb)
        sb = QPushButton("📤 Отправить ответ")
        sb.setMenu(share.send_menu(self, self._answer_file))
        top.addWidget(sb)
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

    def print_chat(self):
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        pr = QPrinter(QPrinter.HighResolution)
        dlg = QPrintDialog(pr, self)
        dlg.setWindowTitle("Печать — выбери принтер")
        if dlg.exec() == QDialog.Accepted:
            self.view.document().print_(pr)

    def _answer_file(self) -> list[str]:
        """Последний ответ ИИ в файл .txt — его и отправляем."""
        from . import share
        ans = next((m["content"] for m in reversed(self.history) if m.get("role") == "assistant"), "")
        if not ans:
            QMessageBox.information(self, APP_NAME, "Пока нечего отправлять: задай вопрос ИИ.")
            return []
        out = share.outgoing_path("Ответ ИИ.txt")
        out.write_text(ans, encoding="utf-8")
        return [str(out)]

    def clear_chat(self):
        self.history.clear()
        self.view.clear()

    def _context(self) -> str:
        from .textio import extract_text
        parts = []
        for f in self.files.paths():
            if Path(f).suffix.lower() in IMG_EXT:
                continue          # картинки ИИ смотрит сам, см. send()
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
            if ai.is_local() and len(system) > 16000:
                system = system[:16000] + "\n…(дальше текст не поместился в память ИИ на компьютере)"
            msgs = self.history[-8:] + [{"role": "user", "content": q}]
            imgs = []
            for f in self.files.paths():
                if Path(f).suffix.lower() in IMG_EXT and len(imgs) < 3:
                    import base64
                    import io
                    from .tools_scan import open_image
                    im = open_image(f).convert("RGB")
                    im.thumbnail((1600, 1600))
                    buf = io.BytesIO()
                    im.save(buf, "JPEG", quality=88)
                    imgs.append(base64.b64encode(buf.getvalue()).decode())
            return ai.chat(msgs, system=system, images=imgs or None, mime="image/jpeg")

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
        self.save_btn = QPushButton("💾 Сохранить как кнопку")
        self.save_btn.setToolTip("Эта цепочка шагов появится на главном экране одной кнопкой")
        self.save_btn.clicked.connect(lambda: self.save_chain(plan))
        row.addWidget(self.save_btn)
        self.open_btn = QPushButton("📂 Открыть результат")
        self.open_btn.setEnabled(False)
        row.addWidget(self.open_btn)
        from . import share
        outs_fn = lambda: [o for o in self.outputs if Path(o).is_file()]
        self.print_btn = QPushButton("🖨 Печать")
        self.print_btn.setEnabled(False)
        self.print_btn.clicked.connect(lambda: share.print_files(self, outs_fn()))
        row.addWidget(self.print_btn)
        self.send_btn = QPushButton("📤 Отправить")
        self.send_btn.setEnabled(False)
        self.send_btn.setMenu(share.send_menu(self, outs_fn, self.logbox.appendPlainText))
        row.addWidget(self.send_btn)
        lay.addLayout(row)
        self.setCentralWidget(root)
        self.outputs: list[str] = []
        self._files = list(files)
        self._plan = plan
        import time as _time
        self._t0 = _time.time()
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
        self.print_btn.setEnabled(bool(self.outputs))
        self.send_btn.setEnabled(bool(self.outputs))
        try:
            from . import history
            if self.outputs:
                history.record_run("chain", "Цепочка: " + " → ".join(TOOLS[s_["tool"]].title for s_ in self._plan["steps"]
                                                                       if s_.get("tool") in TOOLS),
                                   self._files, self.outputs)
        except Exception:
            pass
        acts, self.post_acts = list(getattr(self, "post_acts", []) or []), []
        if self.outputs and acts:
            from . import share
            QTimer.singleShot(700, lambda: share.after(self, [o for o in self.outputs if Path(o).is_file()], acts,
                                                       self.logbox.appendPlainText))
        self.logbox.appendPlainText(f"✔ Всё готово. Файлов: {len(self.outputs)}")
        for o in self.outputs[:30]:
            self.logbox.appendPlainText("   " + o)
        from . import plus
        import time as _time
        for st in self._plan.get("steps", []):
            if st.get("tool") in TOOLS:
                plus.record(st["tool"], self._files, self.outputs, (_time.time() - self._t0) / max(1, len(self._plan["steps"])))
        if self.outputs:
            push_recent("recent_outputs", self.outputs)
            self.main.refresh_recent()
            plus.celebrate(self, "Всё готово!")

    def save_chain(self, plan: dict):
        from PySide6.QtWidgets import QInputDialog
        from . import plus
        name, ok = QInputDialog.getText(self, "Сохранить цепочку", "Как назвать кнопку?",
                                        text=str(plan.get("say", "Моя цепочка"))[:40])
        if ok and name.strip():
            plus.save_chain(name.strip(), plan)
            self.main.rebuild_favs()
            self.main.toast(f"⛓ Кнопка «{name.strip()}» на главном экране")


class UpdateDialog(QDialog):
    """Новая версия: скачать все части установщика и обновиться одной кнопкой."""

    def __init__(self, main, rel: dict):
        super().__init__(main)
        from .core import human_size
        self.main, self.rel = main, rel
        self.setWindowTitle("Обновление")
        self.resize(520, 300)
        lay = QVBoxLayout(self)
        h = QLabel(f"🚀 Вышла версия {rel['version']}")
        h.setObjectName("h1")
        lay.addWidget(h)
        size = sum(a.get("size", 0) for a in rel["assets"])
        t = QLabel(f"У тебя {APP_VERSION}. Скачать {human_size(size)} и обновить? Программа закроется и откроется "
                   "уже новой. Твои настройки, избранное и шаблоны останутся.")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.bar = QProgressBar()
        self.bar.hide()
        lay.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        later = QPushButton("Позже")
        later.clicked.connect(self.reject)
        self.go = QPushButton("⬇ Обновить")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.start)
        row.addWidget(later)
        row.addWidget(self.go)
        lay.addLayout(row)

    def start(self):
        from . import system
        self.go.setEnabled(False)
        self.bar.show()
        self.bar.setMaximum(1000)
        w = Worker(lambda: None)
        w.fn = lambda: system.download_update(self.rel, lambda a, b: w.progress.emit(int(a * 1000 / b), 1000),
                                              w.cancel_event)
        w.progress.connect(lambda i, n: (self.bar.setValue(i), self.status.setText(f"Скачано {i / 10:.0f}%")))
        w.done.connect(self.install)
        w.failed.connect(lambda m: (self.status.setText("✖ " + m.split("\n\n")[0]), self.go.setEnabled(True)))
        self._w = w
        w.start()

    def install(self, exe):
        from . import system
        self.status.setText("Запускаю установку…")
        system.run_installer(exe)
        self.main.really_quit = True
        QApplication.instance().quit()


# ============================================================== настройки

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.resize(720, 720)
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

        from . import theme as _th
        self.palette_box = QComboBox()
        for pid, pal in _th.PALETTES.items():
            self.palette_box.addItem(pal["title"], pid)
        self.palette_box.setCurrentIndex(max(0, self.palette_box.findData(_th.palette_id())))
        form.addRow("Тема оформления:", self.palette_box)
        from . import i18n as _i18n
        self.lang_box = QComboBox()
        for name, code in _i18n.LANGUAGES.items():
            self.lang_box.addItem(name, code)
        self.lang_box.setCurrentIndex(max(0, self.lang_box.findData(get_setting("ui_lang", "ru"))))
        self.lang_box.setToolTip("English переводит названия функций, разделов и кнопки. Нужен перезапуск программы.")
        form.addRow("Язык интерфейса:", self.lang_box)
        self.accent_box = QComboBox()
        self.accent_box.addItem("Как в теме", "")
        for name, col in _th.ACCENTS.items():
            self.accent_box.addItem("●  " + name, col)
        self.accent_box.setCurrentIndex(max(0, self.accent_box.findData(get_setting("accent", ""))))
        form.addRow("Акцентный цвет:", self.accent_box)
        fxrow = QHBoxLayout()
        self.fx_checks = {}
        for key, text in (("fx_background", "3D-фон"), ("fx_transitions", "Переходы"), ("fx_confetti", "Конфетти"),
                          ("sounds", "Звуки")):
            cb = QCheckBox(text)
            cb.setChecked(get_setting(key, True))
            self.fx_checks[key] = cb
            fxrow.addWidget(cb)
        fxrow.addStretch(1)
        form.addRow("Эффекты:", fxrow)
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
        sysrow = QHBoxLayout()
        self.tray_cb = QCheckBox("Работать в трее (Win+Shift+O)")
        self.tray_cb.setChecked(get_setting("tray", True))
        self.upd_cb = QCheckBox("Проверять обновления")
        self.upd_cb.setChecked(get_setting("auto_update", True))
        sysrow.addWidget(self.tray_cb)
        sysrow.addWidget(self.upd_cb)
        sysrow.addStretch(1)
        form.addRow("Система:", sysrow)
        brow = QHBoxLayout()
        for text, fn in (("🔄 Проверить обновления", lambda: parent.check_updates(False) if parent else None),
                         ("🧭 Показать тур", lambda: (self.accept(), parent.start_tour(True)) if parent else None),
                         ("👁 Папки-наблюдатели…", lambda: WatchDialog(self).exec())):
            b = QPushButton(text)
            b.clicked.connect(fn)
            brow.addWidget(b)
        brow.addStretch(1)
        form.addRow("", brow)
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
        set_setting("palette", self.palette_box.currentData())
        set_setting("accent", self.accent_box.currentData())
        if self.lang_box.currentData() != get_setting("ui_lang", "ru"):
            set_setting("ui_lang", self.lang_box.currentData())
            QMessageBox.information(self, APP_NAME, "Язык поменяется после перезапуска программы. / "
                                                    "Restart the app to switch the language.")
        for key, cb in self.fx_checks.items():
            set_setting(key, cb.isChecked())
        set_setting("tray", self.tray_cb.isChecked())
        set_setting("auto_update", self.upd_cb.isChecked())
        par = self.parent()
        if par is not None and hasattr(par, "sound_btn"):
            par.sound_btn.setText("🔊" if get_setting("sounds", True) else "🔇")
        set_setting("office_engine", self.engine.currentData())
        set_setting("soffice_path", self.soffice.text().strip())
        od = self.outdir.text().strip()
        set_setting("output_mode", "folder" if od else "same")
        set_setting("output_folder", od)
        apply_theme(QApplication.instance())
        self.accept()


class WatchDialog(QDialog):
    """Папки-наблюдатели: всё, что попадает в папку, само обрабатывается выбранной функцией."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Папки-наблюдатели")
        self.resize(720, 460)
        lay = QVBoxLayout(self)
        h = QLabel("👁 Папки-наблюдатели")
        h.setObjectName("h1")
        lay.addWidget(h)
        t = QLabel("Кладёшь файл в папку — программа сама его обрабатывает, результат появляется в подпапке «Готово». "
                   "Работает, пока программа открыта или в трее. Файлы, которые уже лежали в папке, не трогаются.")
        t.setWordWrap(True)
        t.setObjectName("muted")
        lay.addWidget(t)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.tool = QComboBox()
        for tid in ("pdf_compress", "office_to_pdf", "images_to_pdf", "ocr", "img_compress", "img_convert",
                    "pdf_to_word", "pdf_watermark", "pdf_numbers", "img_bg_remove", "stamp_pages", "to_txt"):
            if tid in TOOLS:
                self.tool.addItem(f"{TOOLS[tid].emoji} {TOOLS[tid].title}", tid)
        row.addWidget(self.tool, 1)
        add = QPushButton("➕ Добавить папку")
        add.clicked.connect(self.add)
        rem = QPushButton("Удалить")
        rem.clicked.connect(self.remove)
        row.addWidget(add)
        row.addWidget(rem)
        lay.addLayout(row)
        close = QPushButton("Готово")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        lay.addWidget(close)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for r in get_setting("watch", []) or []:
            t = TOOLS.get(r.get("tool"))
            self.list.addItem(f"{r['folder']}   →   {t.title if t else r.get('tool')}")

    def add(self):
        import time as _time
        d = QFileDialog.getExistingDirectory(self, "Какую папку отслеживать")
        if not d:
            return
        rules = list(get_setting("watch", []) or [])
        rules.append({"folder": d, "tool": self.tool.currentData(), "params": {}, "enabled": True,
                      "since": _time.time()})
        set_setting("watch", rules)
        self.refresh()

    def remove(self):
        i = self.list.currentRow()
        rules = list(get_setting("watch", []) or [])
        if 0 <= i < len(rules):
            rules.pop(i)
            set_setting("watch", rules)
            self.refresh()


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
                              ("📊", "Статистика", self.open_stats),
                              ("🔊" if get_setting("sounds", True) else "🔇", "Звуки интерфейса", self.toggle_sounds),
                              ("🌓", "Тёмная / светлая тема", self.toggle_theme),
                              ("⚙  Настройки", "Настройки, темы, ИИ", self.open_settings)):
            b = QPushButton(text)
            b.setObjectName("ghost")
            b.setToolTip(tip)
            b.clicked.connect(fn)
            nl.addWidget(b)
            if tip == "Звуки интерфейса":
                self.sound_btn = b
            if tip == "Статистика":
                self.tour_stats = b
            if tip.startswith("Настройки"):
                self.tour_settings = b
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
        from .i18n import tr
        lay.addWidget(GradientTitle(tr("Всё для документов. С ИИ."), 46))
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
        b1 = QPushButton("📂 Выбрать файлы")
        b1.setToolTip("Документы, таблицы, PDF, фото и картинки — можно сразу несколько")
        b1.clicked.connect(self.pick_files)
        b3 = QPushButton("📋 Вставить")
        b3.setToolTip("Вставить скопированные файлы или скриншот (Ctrl+V)")
        b3.clicked.connect(lambda: self._pasted(self.ai_files.paste()))
        b2 = QPushButton("Очистить")
        b2.clicked.connect(self.ai_files.clear)
        fcol.addWidget(b1)
        fcol.addWidget(b3)
        fcol.addWidget(b2)
        frow.addLayout(fcol)
        il.addLayout(frow)
        dh = QLabel("⤓ Перетащи файлы в любое место окна, выбери кнопкой или вставь Ctrl+V (можно скриншот и фото)")
        dh.setObjectName("muted")
        il.addWidget(dh)
        sugg_host = QWidget()
        self.sugg = FlowLayout(sugg_host, 8)
        il.addWidget(sugg_host)
        self.ai_files.changed.connect(self.update_suggestions)
        self.ai_frame = GlowFrame(inner)
        lay.addWidget(self.ai_frame)

        # --- избранное и свои цепочки
        self.fav_title = QLabel("★ Избранное и мои цепочки")
        self.fav_title.setObjectName("section")
        lay.addWidget(self.fav_title)
        fav_host = QWidget()
        self.fav_flow = FlowLayout(fav_host, 10)
        lay.addWidget(fav_host)
        self.fav_hint = QLabel("Нажми правой кнопкой на любую плитку → «В избранное». Цепочку из нескольких шагов ИИ "
                               "можно сохранить кнопкой «Сохранить как кнопку».")
        self.fav_hint.setObjectName("muted")
        self.fav_hint.setWordWrap(True)
        lay.addWidget(self.fav_hint)

        # --- популярное (бенто)
        h = QLabel("Популярное")
        h.setObjectName("section")
        lay.addWidget(h)
        bento_host = QWidget()
        self.tour_popular = bento_host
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
        self.tour_chips = chips_host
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
        self.rebuild_favs()
        install_paste(self, self.ai_files, after=self._pasted)
        self.really_quit = False
        self.tray = None
        self.hotkey = None
        self.watcher = None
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
        tile.setToolTip(t.desc + "\n\nПравая кнопка — в избранное")
        tile.clicked.connect(lambda tid=t.tid, tl=tile: self.open_tool(tid, self.ai_files.paths(), src=tl))
        tile.setContextMenuPolicy(Qt.CustomContextMenu)
        tile.customContextMenuRequested.connect(lambda pos, tid=t.tid, tl=tile: self.tile_menu(tid, tl, pos))
        return tile

    def tile_menu(self, tid: str, tile, pos):
        from PySide6.QtWidgets import QMenu
        from . import plus
        m = QMenu(self)
        fav = tid in plus.favorites()
        a1 = m.addAction("☆ Убрать из избранного" if fav else "★ В избранное")
        a2 = m.addAction("Открыть")
        act = m.exec(tile.mapToGlobal(pos))
        if act == a1:
            on = plus.toggle_favorite(tid)
            self.rebuild_favs()
            self.toast("★ Добавлено в избранное" if on else "Убрано из избранного")
        elif act == a2:
            self.open_tool(tid, self.ai_files.paths(), src=tile)

    def rebuild_favs(self):
        from . import plus
        clear_layout(self.fav_flow)
        favs, cs = plus.favorites(), plus.chains()
        for i, tid in enumerate(favs):
            self.fav_flow.addWidget(self._make_tile(TOOLS[tid], delay=0.03 * i))
        for c in cs:
            b = QPushButton(f"⛓ {c['name']}")
            b.setObjectName("recentChip")
            b.setToolTip(" → ".join(TOOLS[s['tool']].title for s in c["steps"] if s.get("tool") in TOOLS)
                         + "\n\nПравая кнопка — удалить")
            b.clicked.connect(lambda _=False, cc=c: self.run_chain(cc))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, cc=c, bb=b: self._chain_menu(cc, bb, pos))
            self.fav_flow.addWidget(b)
        self.fav_hint.setVisible(not favs and not cs)
        QTimer.singleShot(0, self._fit_big)

    def _chain_menu(self, c, b, pos):
        from PySide6.QtWidgets import QMenu
        from . import plus
        m = QMenu(self)
        a = m.addAction("Удалить цепочку")
        if m.exec(b.mapToGlobal(pos)) == a:
            plus.delete_chain(c["name"])
            self.rebuild_favs()

    def run_chain(self, c: dict):
        files = self.ai_files.paths()
        if not files:
            files = QFileDialog.getOpenFileNames(self, f"Файлы для «{c['name']}»")[0]
            if not files:
                return
        w = ChainWindow({"steps": c["steps"], "say": c.get("say") or c["name"]}, files, self)
        w.show()
        self.windows.append(w)

    def pick_files(self):
        flt = ("Все поддерживаемые (*.pdf *.doc *.docx *.odt *.rtf *.txt *.md *.xls *.xlsx *.csv *.ods *.ppt *.pptx "
               "*.odp *.html *.jpg *.jpeg *.png *.webp *.heic *.heif *.bmp *.gif *.tif *.tiff);;"
               "Фото и картинки (*.jpg *.jpeg *.png *.webp *.heic *.heif *.bmp *.gif *.tif *.tiff);;Все файлы (*)")
        paths, _ = QFileDialog.getOpenFileNames(self, "Выбрать файлы", "", flt)
        if paths:
            self.ai_files.add_paths(paths)

    def _pasted(self, n: int):
        self.toast(f"📋 Вставлено файлов: {n}" if n else "В буфере обмена нет файлов или картинки")

    def update_suggestions(self):
        """Бросил файл — сразу видно три подходящих действия."""
        from . import plus
        clear_layout(self.sugg)
        files = self.ai_files.paths()
        tids = plus.suggestions(files)
        if not tids:
            return
        lbl = QLabel("✨ Предлагаю:")
        lbl.setObjectName("muted")
        self.sugg.addWidget(lbl)
        from .fx import tile_colors
        for tid in tids:
            t = TOOLS[tid]
            b = QPushButton(f"{t.emoji}  {plus.SHORT.get(tid, t.title)}")
            b.setObjectName("suggest")
            c1, c2 = tile_colors(self.tool_index.get(tid, 0))
            b.setStyleSheet(f"QPushButton#suggest {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {c1.name()},"
                            f" stop:1 {c2.name()}); color: white; border: none; border-radius: 14px; padding: 7px 16px; }}"
                            f"QPushButton#suggest:hover {{ border: 2px solid white; }}")
            b.setToolTip(t.desc)
            b.clicked.connect(lambda _=False, tt=tid, bb=b: self.quick_action(tt, bb))
            self.sugg.addWidget(b)

    def quick_action(self, tid: str, src=None):
        t = TOOLS[tid]
        win = self.open_tool(tid, self.ai_files.paths(), src=src)
        if isinstance(win, ToolWindow) and get_setting("ai_autorun", True) and \
                not any(p.kind in ("text", "multiline", "password") and not p.default and p.key in
                        ("text", "new_password", "instruction", "password", "url") for p in t.params) and not t.confirm:
            QTimer.singleShot(500, win.run_tool)

    def open_stats(self):
        from .plus import StatsWindow
        StatsWindow(self).exec()

    def toggle_sounds(self):
        on = not get_setting("sounds", True)
        set_setting("sounds", on)
        self.sound_btn.setText("🔊" if on else "🔇")
        self.toast("Звуки включены" if on else "Звуки выключены")
        if on:
            from . import plus
            plus.play("click")

    def start_tour(self, force: bool = False):
        from . import plus
        if get_setting("tour_done", False) and not force:
            return
        steps = [(None, "Привет! Это Office Studio 👋", "Короткий тур на полминуты: где что лежит и как ИИ всё делает сам."),
                 (self.ai_frame, "Главное поле", "Кладёшь сюда файл (перетащи, «Выбрать файлы» или Ctrl+V) и пишешь "
                                                 "или говоришь 🎤, что сделать. ИИ сам выберет функцию, откроет её и сделает."),
                 (self.tour_popular, "Популярное", "Самые нужные функции. Каждая плитка показывает анимацией, что она делает."),
                 (self.tour_chips, "Все функции по разделам", "PDF, Word, Excel, сканы, картинки, QR, подписи и многое другое. "
                                                              "Правая кнопка на плитке — в избранное."),
                 (self.search, "Поиск", "Ищи по словам: «сжать», «пдф в ворд». Ctrl+K — палитра команд."),
                 (self.tour_settings, "Настройки", "Темы оформления и цвет, ИИ, звуки, папки-наблюдатели, обновления.")]
        self._tour = plus.Tour(self, steps)

    def closeEvent(self, e):
        if (not self.really_quit and self.tray is not None and get_setting("tray", True)
                and QApplication.platformName() != "offscreen"):
            e.ignore()
            self.hide()
            if not get_setting("tray_told", False):
                self.tray.note("Office Studio работает в трее и следит за папками. Win+Shift+O — открыть. "
                               "Выход — правой кнопкой по значку.")
                set_setting("tray_told", True)
            return
        super().closeEvent(e)

    def start_services(self, tray: bool = True):
        """Трей, горячая клавиша, папки-наблюдатели, проверка обновлений — после показа окна."""
        from . import system
        if tray and get_setting("tray", True):
            try:
                self.tray = system.Tray(self)
            except Exception:
                self.tray = None
        self.hotkey = system.HotKey(self.summon)
        self.watcher = system.FolderWatcher(self)
        self.watcher.processed.connect(self._watched)
        if get_setting("auto_update", True):
            QTimer.singleShot(15000, lambda: self.check_updates(quiet=True))

    def summon(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.aibar.edit.setFocus()

    def _watched(self, path: str, outs: list):
        msg = f"Папка-наблюдатель: {Path(path).name} → готово ({len(outs)})" if outs else \
            f"Папка-наблюдатель: не получилось обработать {Path(path).name}"
        self.toast(msg)
        if self.tray and not self.isVisible():
            self.tray.note(msg)
        self.refresh_recent()

    def check_updates(self, quiet: bool = False):
        from . import system
        w = Worker(system.newer_available)
        w.done.connect(lambda rel: self._update_found(rel, quiet))
        w.failed.connect(lambda m: None if quiet else info(self, "Не удалось проверить обновления."))
        self._upd_w = w
        w.start()

    def _update_found(self, rel, quiet: bool):
        if not rel:
            if not quiet:
                info(self, f"У тебя последняя версия ({APP_VERSION}).")
            return
        UpdateDialog(self, rel).exec()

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
    def open_tool(self, tid: str, files: list[str] | None = None, src=None):
        from . import plus
        from .fx import tile_colors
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
        rect = None
        if src is not None:
            from PySide6.QtCore import QRect, QPoint
            rect = QRect(src.mapToGlobal(QPoint(0, 0)), src.size())
        plus.morph_open(w, rect, tile_colors(self.tool_index.get(tid, 0)))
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
        from . import theme
        if theme.is_dark():
            set_setting("last_dark_palette", theme.palette_id())
            set_setting("palette", "light")
        else:
            set_setting("palette", get_setting("last_dark_palette", "aurora"))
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
        from . import share
        acts = share.intents(text)
        if files and acts and not share.strip_intents(text):
            # просьба только «распечатай / отправь» — делаем это с самими файлами, без лишних окон
            self.aibar.say("✔ " + ", ".join({"print": "Печатаю", "email": "Готовлю письмо", "menu": "Выбери, куда отправить"}
                                            .get(a, "Отправляю") for a in acts))
            share.after(self, files, acts, self.toast)
            return
        self._post_acts = acts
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
        plan_text = text + (" (печать и отправку программа сделает сама после, это не шаг плана)" if acts else "")
        w = Worker(ai.plan_chain, files, plan_text, unbuilt)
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
        post = list(getattr(self, "_post_acts", []) or [])
        self._post_acts = []
        if len(steps) > 1:
            self.aibar.say("✔ " + say)
            w = ChainWindow({**res, "steps": steps}, files, self)
            w.post_acts = post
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
            win.post_acts = post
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
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan, tools_files, tools_data, tools_media, tools_books, tools_print, tools_proof, tools_lang  # noqa: F401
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
        # печать (в PDF-принтер, без окна) и понимание «распечатай / отправь»
        from . import share
        from PySide6.QtPrintSupport import QPrinter
        app = QApplication.instance() or QApplication(["selftest"])
        pr = QPrinter(QPrinter.HighResolution)
        pr.setOutputFormat(QPrinter.PdfFormat)
        pr.setOutputFileName(str(d / "printed.pdf"))
        (d / "note.txt").write_text("Проверка печати\nвторая строка", encoding="utf-8")
        assert share.print_files(None, [str(d / "t.pdf"), str(d / "note.txt")], printer=pr), "print"
        with pymupdf.open(d / "printed.pdf") as pd_:
            assert pd_.page_count >= 2, "print pages"
        assert share.intents("сожми и отправь на почту") == ["email"]
        assert share.intents("распечатай") == ["print"] and not share.strip_intents("распечатай")
        assert share.intents("поставь печать на документ") == []
        assert share.intents("скинь в телеграм") == ["telegram"]
        # этап 4: архивы с паролем, переименование с откатом, сравнение, данные, скрытые данные, поиск
        from . import history
        w4 = d / "e4"
        w4.mkdir()
        for i in range(3):
            (w4 / f"f{i}.txt").write_text(f"строка {i} договор", encoding="utf-8")
        src = [str(w4 / f"f{i}.txt") for i in range(3)]
        rc = lambda tid, files, **kw: TOOLS[tid].run(RunContext(files, coerce_params(TOOLS[tid], kw), log=lambda m: None))
        z = rc("archive_make", src, format="ZIP", password="7788")
        z7 = rc("archive_make", src, format="7z", name="x7")
        ex = rc("archive_extract", z + z7, password="7788")
        assert all(Path(e).is_dir() and len(list(Path(e).iterdir())) == 3 for e in ex), "archives"
        ctx = RunContext(src, coerce_params(TOOLS["files_rename"], {"template": "Док {n}"}), log=lambda m: None)
        TOOLS["files_rename"].run(ctx)
        assert (w4 / "Док 001.txt").exists()
        rid = history.record_run("files_rename", "test", src, [], ctx.moves)
        history.undo(rid)
        assert (w4 / "f0.txt").exists() and not (w4 / "Док 001.txt").exists(), "undo"
        (w4 / "v2.txt").write_text("строка 0 договор изменён", encoding="utf-8")
        assert rc("compare_docs", [src[0], str(w4 / "v2.txt")]), "compare"
        (w4 / "t.csv").write_text("a;b\n1;2\n", encoding="utf-8")
        js = rc("data_convert", [str(w4 / "t.csv")], format="JSON")
        assert '"a": 1' in Path(js[0]).read_text("utf-8"), "json"
        from PIL import Image
        im = Image.new("RGB", (40, 40), "red")
        ex_ = im.getexif()
        ex_[0x010F] = "Cam"
        im.save(w4 / "p.jpg", exif=ex_)
        mc = rc("meta_clean", [str(w4 / "p.jpg")])
        assert not dict(Image.open(mc[0]).getexif()), "meta"
        from .win4 import match
        assert match("Договора поставки", "договор", "Все слова", True), "search"
        assert router.best("распакуй архив", ["a.zip"])[1].tid == "archive_extract"
        # этап 5: видео и звук, книги, печать на листе, буклет, орфография, ГОСТ, транслит
        w5 = d / "e5"
        w5.mkdir()
        from .tools_media import ffmpeg, probe
        import subprocess as _sp
        _sp.run([ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25", "-f", "lavfi",
                 "-i", "sine=frequency=440", "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                 str(w5 / "v.mov")], check=True, creationflags=0x08000000 if sys.platform == "win32" else 0)
        mp4 = rc("media_convert", [str(w5 / "v.mov")])
        assert probe(mp4[0])["video"] and probe(mp4[0])["audio"], "mp4"
        assert rc("media_convert", [str(w5 / "v.mov")], format="GIF (анимация)"), "gif"
        mp3 = rc("media_audio", [str(w5 / "v.mov")])
        assert probe(mp3[0])["audio"] and not probe(mp3[0])["video"], "mp3"
        cut = rc("media_trim", [mp4[0]], start="0:01", end="0:02")
        assert 0.8 < probe(cut[0])["duration"] < 1.3, "trim"
        from docx import Document
        doc = Document()
        doc.add_heading("Глава 1", 1)
        doc.add_paragraph("Корова шла по дороге. " * 30)
        doc.add_heading("Глава 2", 1)
        doc.add_paragraph("Карова шла по дароге. " * 5)
        doc.save(w5 / "book.docx")
        ep = rc("ebook_convert", [str(w5 / "book.docx")], format="EPUB")
        fb = rc("ebook_convert", ep, format="FB2")
        pdf_b = rc("ebook_convert", fb, format="PDF (A5, как книга)")
        with pymupdf.open(pdf_b[0]) as bk:
            assert bk.page_count >= 3 and "Корова" in bk[1].get_text(), "ebook pdf"
        assert rc("print_nup", pdf_b, per="4") and rc("print_booklet", pdf_b), "nup/booklet"
        from .tools_proof import check_words
        bad = {w for _, _, w, _ in check_words("Корова шла по дороге, а карова шла по дароге.")}
        assert bad == {"карова", "дароге"}, f"spell {bad}"
        g = rc("gost_check", [str(w5 / "book.docx")])
        gd = Document(g[0])
        assert round(gd.sections[0].left_margin / 36000) == 30, "gost"
        from .tools_lang import translit
        assert translit("Щукин Юрий") == "Shchukin Iurii", "translit"
        assert router.best("сожми видео", ["a.mp4"])[1].tid == "media_compress"
        if sys.platform == "win32":      # озвучка голосом Windows и обратно в текст (на сервере может не быть голосов)
            try:
                from .tools_media import speak_to_wav, transcribe
                speak_to_wav("один два три", w5 / "say.wav")
                if (w5 / "say.wav").stat().st_size > 1000:
                    transcribe(str(w5 / "say.wav"), RunContext([], {}, log=lambda m: None))
            except UserError:
                raise
            except Exception as e:
                Path.home().joinpath("officestudio_selftest_tts.txt").write_text(str(e), "utf-8")
        del app
    return 0


def aitest() -> int:
    """Проверка встроенного ИИ в собранной программе: запуск, ответ по-русски, выбор функций по просьбам."""
    import time as _t
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan, tools_files, tools_data, tools_media, tools_books, tools_print, tools_proof, tools_lang  # noqa: F401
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
                 ("распознай текст на фото", ["скан.jpg"], ["ocr"]),
                 ("распакуй архив", ["фото.zip"], ["archive_extract"]),
                 ("сравни, что изменилось между версиями договора", ["договор_v1.docx", "договор_v2.docx"],
                  ["compare_docs"]),
                 ("сожми видео, чтобы отправить в телеграм", ["ролик.mp4"], ["media_compress"])]
        for req, files, want in cases:
            t0 = _t.time()
            try:
                plan = ai.plan_chain(files, req, "")
                got = [s["tool"] for s in plan.get("steps", [])]
                good = got == want
                if "pdf_compress" in got and "посильнее" in req:   # слово «посильнее» должно дать сильное сжатие
                    good = good and plan["steps"][0]["params"].get("level", "").startswith("Сильн")
                if "pdf_protect" in got:      # пароль должен попасть именно в «новый пароль»
                    good = good and any(s.get("params", {}).get("new_password") == "2580" for s in plan["steps"])
                ok += good
                rep.append(f"{'✔' if good else '✖'} «{req}» → {got} {[s.get('params') for s in plan.get('steps', [])]} "
                           f"({_t.time() - t0:.0f} с)")
            except Exception as e:
                rep.append(f"✖ «{req}» → ошибка {e}")
    except Exception:
        rep.append(traceback.format_exc())
    finally:
        localai.stop()
    rep.append(f"ИТОГ: {ok} из 8")
    text = "\n".join(rep)
    (Path.home() / "officestudio_aitest.txt").write_text(text, "utf-8")
    return 0 if ok >= 7 else 5


def uitest(shots_dir: str | None) -> int:
    """Открывает главное окно и каждое окно программы, жмёт основные кнопки и закрывает. Для проверки сборки."""
    import tempfile
    import time as _t
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan, tools_files, tools_data, tools_media, tools_books, tools_print, tools_proof, tools_lang  # noqa: F401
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
        set_setting("palette", "light" if theme == "light" else "aurora")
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
        # 3.1: статистика, наблюдатели, обновление, тур, подсказки, конфетти, темы
        from . import plus
        for dlg in (plus.StatsWindow(m), WatchDialog(m),
                    UpdateDialog(m, {"version": "99.0.0", "assets": [{"name": "OfficeStudio-Setup.exe", "size": 1}]})):
            dlg.show()
            pump(0.3)
            if shots:
                dlg.grab().save(str(shots / f"{type(dlg).__name__}_{theme}.png"))
            dlg.close()
        m.start_tour(True)
        pump(0.3)
        if shots:
            m.grab().save(str(shots / f"tour_{theme}.png"))
        m._tour.close_tour()
        plus.celebrate(m, "Готово!")
        pump(0.4)
        m.really_quit = True
        m.close()
        pump(0.2)
    for pid in ("neon", "graphite"):
        set_setting("palette", pid)
        apply_theme(app)
        m2 = MainWindow([])
        m2.show()
        pump(0.4)
        if shots:
            m2.grab().save(str(shots / f"palette_{pid}.png"))
        m2.really_quit = True
        m2.close()
    set_setting("palette", "aurora")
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
    from . import tools_convert, tools_pdf, tools_ai, tools_office, tools_scan, tools_files, tools_data, tools_media, tools_books, tools_print, tools_proof, tools_lang  # noqa: F401  (регистрация инструментов)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    icon = resource_dir() / "assets" / "icon.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    apply_theme(app)
    from . import plus, system, localai
    splash = None
    hidden = "--tray" in argv            # автозапуск с Windows: сразу в трей
    if QApplication.platformName() != "offscreen" and not hidden:
        splash = plus.make_splash()
        splash.show()
        plus.splash_message(splash, "Загружаю функции…")
    load_plugins()
    from . import i18n
    i18n.apply_to_registry()
    i18n.install(app)
    action, files = system.parse_cli(argv)
    if splash:
        plus.splash_message(splash, "Готовлю окно…")
    win = MainWindow(files)
    if not hidden:
        win.show()
    if splash:
        splash.finish(win)
    if ai.current_pid() == "builtin" and localai.has_bundled() and not hidden:
        QTimer.singleShot(1500, localai.warmup)      # модель грузится в фоне, пока человек смотрит на экран
    app.aboutToQuit.connect(localai.stop)
    win.start_services(tray=(action == "open"))
    from . import history
    QTimer.singleShot(20000, history.auto_clean)
    if win.tray is not None and get_setting("tray", True):
        app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(lambda: win.hotkey.release() if win.hotkey else None)
    # запуск из меню проводника: «Office Studio → В PDF / Сжать / Распознать…»
    if action not in ("open",) and files:
        if action == "ask":
            QTimer.singleShot(300, lambda: (win.aibar.edit.setFocus(), win.toast("Напиши или скажи 🎤, что сделать с файлом")))
        else:
            tid = system.tool_for_action(action, files)
            if tid:
                QTimer.singleShot(400, lambda: win.quick_action(tid))
            else:
                QTimer.singleShot(400, lambda: win.toast("Для этого файла такое действие не подходит — "
                                                         "выбери функцию или спроси ИИ"))
    elif not files and not hidden:
        QTimer.singleShot(900, win.start_tour)
    if hidden and win.tray is None:
        win.show()
    return app.exec()
