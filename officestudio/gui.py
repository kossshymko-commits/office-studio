"""Интерфейс Office Studio (PySide6)."""
from __future__ import annotations

import importlib.util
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
* { font-family: 'Segoe UI', 'Arial'; font-size: 10.5pt; }
QWidget { background: #1d1f25; color: #e7e8ec; }
QMainWindow, QDialog { background: #1d1f25; }
QLineEdit, QPlainTextEdit, QTextBrowser, QListWidget, QComboBox, QSpinBox {
  background: #262931; border: 1px solid #383c47; border-radius: 8px; padding: 6px; selection-background-color: #4f7cff; }
QLineEdit:focus, QPlainTextEdit:focus { border: 1px solid #5b8cff; }
QPushButton { background: #2f333d; border: 1px solid #3d4250; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: #383d49; }
QPushButton#primary { background: #4f7cff; border: none; color: white; font-weight: 600; }
QPushButton#primary:hover { background: #6a90ff; }
QPushButton#primary:disabled { background: #3a4466; color: #aab; }
QToolButton#tile { background: #262931; border: 1px solid #343845; border-radius: 14px; padding: 10px; color: #e7e8ec; }
QToolButton#tile:hover { background: #2e3240; border: 1px solid #5b8cff; }
QToolButton#tileSoon { background: #22242b; border: 1px dashed #3b3f4b; border-radius: 14px; padding: 10px; color: #8a8f9c; }
QListWidget#groups { border: none; background: #191b20; font-size: 10.5pt; }
QListWidget#groups::item { padding: 7px 8px; border-radius: 8px; }
QListWidget#groups::item:selected { background: #2f3a5c; color: white; }
QFrame#aibox { background: #232737; border: 1px solid #3a4470; border-radius: 12px; }
QLabel#muted { color: #9aa0ad; }
QLabel#h1 { font-size: 17pt; font-weight: 600; }
QLabel#h2 { font-size: 13pt; font-weight: 600; }
QProgressBar { border: 1px solid #383c47; border-radius: 6px; text-align: center; height: 16px; }
QProgressBar::chunk { background: #4f7cff; border-radius: 6px; }
QScrollArea { border: none; }
"""

LIGHT = """
* { font-family: 'Segoe UI', 'Arial'; font-size: 10.5pt; }
QWidget { background: #f5f6fa; color: #1d2030; }
QLineEdit, QPlainTextEdit, QTextBrowser, QListWidget, QComboBox, QSpinBox {
  background: #ffffff; border: 1px solid #cfd3de; border-radius: 8px; padding: 6px; selection-background-color: #4f7cff; selection-color: white; }
QPushButton { background: #ffffff; border: 1px solid #cfd3de; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: #eef1f8; }
QPushButton#primary { background: #3d6bff; border: none; color: white; font-weight: 600; }
QToolButton#tile { background: #ffffff; border: 1px solid #dde1ea; border-radius: 14px; padding: 10px; }
QToolButton#tile:hover { border: 1px solid #3d6bff; background: #f0f4ff; }
QToolButton#tileSoon { background: #eef0f5; border: 1px dashed #c9cdd8; border-radius: 14px; padding: 10px; color: #8a8f9c; }
QListWidget#groups { border: none; background: #eceef4; }
QListWidget#groups::item { padding: 7px 8px; border-radius: 8px; }
QListWidget#groups::item:selected { background: #d6e0ff; color: #10183a; }
QFrame#aibox { background: #eaf0ff; border: 1px solid #b9c9ff; border-radius: 12px; }
QLabel#muted { color: #6b7080; }
QLabel#h1 { font-size: 17pt; font-weight: 600; }
QLabel#h2 { font-size: 13pt; font-weight: 600; }
QProgressBar { border: 1px solid #cfd3de; border-radius: 6px; text-align: center; height: 16px; }
QProgressBar::chunk { background: #3d6bff; border-radius: 6px; }
QScrollArea { border: none; }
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

    def __init__(self, fn: Callable[..., Any], *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.cancel_event = threading.Event()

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
        h = QLabel(f"{tool.emoji}  {tool.title}")
        h.setObjectName("h1")
        lay.addWidget(h)
        d = QLabel(tool.desc)
        d.setObjectName("muted")
        d.setWordWrap(True)
        lay.addWidget(d)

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
            self.aibar.say("ИИ ещё не настроен: нажми ⚙ Настройки в главном окне и вставь ключ.")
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
            info(self, "ИИ ещё не настроен: открой ⚙ Настройки в главном окне и вставь ключ.")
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
        self.prov.setCurrentIndex(max(0, self.prov.findData(get_setting("ai_provider", "gemini"))))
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
        b = QPushButton("Загрузить список")
        b.clicked.connect(self.load_models)
        mrow.addWidget(b)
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
        self.test_lbl.setText("Проверяю…")
        QApplication.processEvents()
        try:
            ans = ai.chat([{"role": "user", "content": "Ответь одним словом: работает?"}], max_tokens=50)
            self.test_lbl.setText("✔ ИИ отвечает: " + ans.strip()[:80])
        except Exception as e:
            self.test_lbl.setText("✖ " + str(e)[:300])

    def _apply(self):
        set_setting("ai_provider", self.prov.currentData())
        set_setting("ai_keys", self._keys)
        set_setting("ai_models", self._models)
        set_setting("ai_base_urls", self._bases)

    def save(self):
        self._stash()
        self._apply()
        set_setting("ai_autorun", self.autorun.isChecked())
        set_setting("theme", self.theme.currentData())
        set_setting("office_engine", self.engine.currentData())
        set_setting("soffice_path", self.soffice.text().strip())
        od = self.outdir.text().strip()
        set_setting("output_mode", "folder" if od else "same")
        set_setting("output_folder", od)
        apply_theme(QApplication.instance())
        self.accept()


# ============================================================== плитка

class Tile(QToolButton):
    def __init__(self, emoji: str, title: str, sub: str = "", soon: bool = False):
        super().__init__()
        self.setObjectName("tileSoon" if soon else "tile")
        self.setFixedSize(210, 108)
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 8)
        lay.setSpacing(4)
        e = QLabel(emoji)
        e.setAlignment(Qt.AlignCenter)
        e.setStyleSheet("font-size: 22pt; background: transparent; border: none;")
        e.setAttribute(Qt.WA_TransparentForMouseEvents)
        t = QLabel(title + (f"<br><span style='font-size:9pt'>{sub}</span>" if sub else ""))
        t.setAlignment(Qt.AlignCenter)
        t.setWordWrap(True)
        t.setStyleSheet("background: transparent; border: none;" + ("color:#8a8f9c;" if soon else ""))
        t.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(e)
        lay.addWidget(t, 1)


# ============================================================== главное окно

class MainWindow(QMainWindow):
    def __init__(self, files: list[str] | None = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1260, 820)
        self.windows: list[QWidget] = []
        self.current_group = "all"

        root = QWidget()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # левая колонка — группы
        self.groups = QListWidget()
        self.groups.setObjectName("groups")
        self.groups.setFixedWidth(300)
        self.groups.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.groups.addItem(self._gitem("all", "🏠  Все функции"))
        for g in GROUPS:
            n = len([t for t in TOOLS.values() if t.group == g.gid])
            suffix = "" if (n or g.stage == 1) else "  · скоро"
            self.groups.addItem(self._gitem(g.gid, f"{g.emoji}  {g.num}. {g.title}{suffix}"))
        self.groups.setCurrentRow(0)
        self.groups.currentItemChanged.connect(lambda cur, prev: self.select_group(cur.data(Qt.UserRole) if cur else "all"))
        outer.addWidget(self.groups)

        # центр
        center = QWidget()
        lay = QVBoxLayout(center)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(12)
        top = QHBoxLayout()
        title = QLabel(f"📎 {APP_NAME}")
        title.setObjectName("h1")
        top.addWidget(title)
        top.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎 Поиск функции: «пдф в ворд», «сжать», «пароль»…")
        self.search.setMinimumWidth(340)
        self.search.textChanged.connect(lambda: self.rebuild_tiles())
        top.addWidget(self.search)
        theme_btn = QPushButton("🌓")
        theme_btn.setToolTip("Тёмная / светлая тема")
        theme_btn.clicked.connect(self.toggle_theme)
        top.addWidget(theme_btn)
        set_btn = QPushButton("⚙ Настройки")
        set_btn.clicked.connect(self.open_settings)
        top.addWidget(set_btn)
        lay.addLayout(top)

        # главный ИИ
        self.aibar = AIBar("Что сделать? Например: «эти сканы в один PDF, сожми и поставь пароль 2580» "
                           "или «перескажи договор в 10 пунктов»")
        self.aibar.submitted.connect(self.ai_global)
        lay.addWidget(self.aibar)
        frow = QHBoxLayout()
        self.ai_files = FileList()
        self.ai_files.setMaximumHeight(90)
        self.ai_files.setToolTip("Перетащи сюда файлы для ИИ или для плиток")
        frow.addWidget(self.ai_files, 1)
        fcol = QVBoxLayout()
        b1 = QPushButton("➕ Файлы")
        b1.clicked.connect(lambda: self.ai_files.add_paths(QFileDialog.getOpenFileNames(self, "Файлы")[0]))
        b2 = QPushButton("Очистить")
        b2.clicked.connect(self.ai_files.clear)
        fcol.addWidget(b1)
        fcol.addWidget(b2)
        frow.addLayout(fcol)
        lay.addLayout(frow)
        self.files_hint = QLabel("Перетащи файлы в окно: они попадут в выбранную плитку или к ИИ.")
        self.files_hint.setObjectName("muted")
        lay.addWidget(self.files_hint)

        self.group_title = QLabel("")
        self.group_title.setObjectName("h2")
        lay.addWidget(self.group_title)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        lay.addWidget(self.scroll, 1)
        outer.addWidget(center, 1)

        # правая колонка — недавние
        right = QWidget()
        right.setFixedWidth(280)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(10, 16, 14, 16)
        t1 = QLabel("🕘 Недавние результаты")
        t1.setObjectName("h2")
        rl.addWidget(t1)
        self.recent_out = QListWidget()
        self.recent_out.itemDoubleClicked.connect(lambda it: open_path(it.data(Qt.UserRole)))
        rl.addWidget(self.recent_out, 1)
        t2 = QLabel("📂 Недавние файлы")
        t2.setObjectName("h2")
        rl.addWidget(t2)
        self.recent_in = QListWidget()
        self.recent_in.itemDoubleClicked.connect(lambda it: self.ai_files.add_paths([it.data(Qt.UserRole)]))
        self.recent_in.setToolTip("Двойной щелчок — добавить к файлам для ИИ и плиток")
        rl.addWidget(self.recent_in, 1)
        outer.addWidget(right)

        self.setCentralWidget(root)
        self.setAcceptDrops(True)
        self.refresh_recent()
        self.rebuild_tiles()
        if files:
            self.ai_files.add_paths(files)
        if not ai.is_configured():
            self.aibar.say("ИИ ещё не подключён. Нажми ⚙ Настройки и вставь бесплатный ключ Gemini, "
                           "остальные функции уже работают.")

    @staticmethod
    def _gitem(gid: str, text: str) -> QListWidgetItem:
        it = QListWidgetItem(text)
        it.setData(Qt.UserRole, gid)
        return it

    # ----- перетаскивание
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.ai_files.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    # ----- плитки
    def select_group(self, gid: str):
        self.current_group = gid
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.rebuild_tiles()

    def _matches(self, t: Tool, q: str) -> bool:
        hay = f"{t.title} {t.desc} {t.keywords} {GROUP_BY_ID.get(t.group).title if t.group in GROUP_BY_ID else ''}".lower()
        return all(w in hay for w in q.lower().split())

    def rebuild_tiles(self, force: bool = True):
        vw = self.scroll.viewport().width()
        cols = max(1, (vw - 10) // 224) if vw > 300 else 3
        if not force and cols == getattr(self, "_cols", None):
            return
        self._cols = cols
        q = self.search.text().strip()
        gid = self.current_group
        if q:
            tools = [t for t in TOOLS.values() if self._matches(t, q)]
            self.group_title.setText(f"Найдено: {len(tools)}")
            soon = [g for g in GROUPS if not any(t.group == g.gid for t in TOOLS.values())
                    and all(w in (g.title + ' ' + g.plan).lower() for w in q.lower().split())]
        elif gid == "all":
            tools = list(TOOLS.values())
            self.group_title.setText(f"Готово функций: {len(tools)}. Серые плитки появятся в следующих версиях")
            soon = [g for g in GROUPS if g.stage > 1 and not any(t.group == g.gid for t in TOOLS.values())]
        else:
            g = GROUP_BY_ID[gid]
            tools = [t for t in TOOLS.values() if t.group == gid]
            self.group_title.setText(f"{g.emoji} {g.title}")
            soon = [] if tools else [g]
        order = {g.gid: i for i, g in enumerate(GROUPS)}
        tools.sort(key=lambda t: order.get(t.group, 99))
        host = QWidget()
        grid = QGridLayout(host)
        grid.setSpacing(12)
        grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        tiles = [self._tile(t) for t in tools] + [self._soon_tile(g) for g in soon]
        for i, w in enumerate(tiles):
            grid.addWidget(w, i // cols, i % cols)
        old = self.scroll.takeWidget()
        self.scroll.setWidget(host)
        if old is not None:
            old.deleteLater()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, lambda: self.rebuild_tiles(force=False))

    def _tile(self, t: Tool) -> QToolButton:
        b = Tile(t.emoji, t.title)
        b.setToolTip(t.desc)
        b.clicked.connect(lambda _=False, tid=t.tid: self.open_tool(tid, self.ai_files.paths()))
        return b

    def _soon_tile(self, g) -> QToolButton:
        ready = g.stage == 1
        b = Tile(g.emoji, g.title, "уже встроено" if ready else f"версия этапа {g.stage}", soon=not ready)
        b.setToolTip(g.plan)
        tail = "Уже работает во всей программе." if ready else f"Появится в версии этапа {g.stage}."
        b.clicked.connect(lambda _=False, gg=g, tl=tail: info(self, f"{gg.emoji} {gg.title}\n\n{gg.plan}\n\n{tl}",
                                                              gg.title))
        return b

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
            w = ToolWindow(t, [f for f in files], self)
        w.show()
        self.windows.append(w)
        self.windows = [x for x in self.windows if x.isVisible()]
        return w

    def open_settings(self):
        SettingsDialog(self).exec()
        if ai.is_configured():
            self.aibar.say("")

    def toggle_theme(self):
        set_setting("theme", "light" if get_setting("theme") == "dark" else "dark")
        apply_theme(QApplication.instance())

    def refresh_recent(self):
        for lst, key in ((self.recent_out, "recent_outputs"), (self.recent_in, "recent_files")):
            lst.clear()
            for p in get_setting(key, [])[:25]:
                if Path(p).exists():
                    it = QListWidgetItem(Path(p).name)
                    it.setToolTip(p)
                    it.setData(Qt.UserRole, p)
                    lst.addItem(it)

    # ----- главный ИИ
    def ai_global(self, text: str):
        if not ai.is_configured():
            self.aibar.say("ИИ ещё не подключён: нажми ⚙ Настройки и вставь ключ.")
            return
        self.aibar.busy(True)
        files = self.ai_files.paths()
        unbuilt = ", ".join(f"{g.title} (этап {g.stage})" for g in GROUPS
                            if not any(t.group == g.gid for t in TOOLS.values()))
        w = Worker(ai.plan_chain, files, text, unbuilt)
        w.done.connect(lambda res: self._global_done(res, files))
        w.failed.connect(lambda m: (self.aibar.busy(False), self.aibar.say("✖ " + m.split("\n\n")[0])))
        self._ai_w = w
        w.start()

    def _global_done(self, res: dict, files: list[str]):
        self.aibar.busy(False)
        if res.get("answer"):
            self.aibar.say(str(res["answer"]))
            return
        steps = [s for s in res.get("steps", []) if s.get("tool") in TOOLS]
        if not steps:
            self.aibar.say("ИИ не понял, какой инструмент нужен. Попробуй сказать иначе или выбери плитку.")
            return
        self.aibar.say("✔ " + str(res.get("say", "")))
        w = ChainWindow(res, files, self)
        w.show()
        self.windows.append(w)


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
    from . import tools_convert, tools_pdf, tools_ai, tools_office  # noqa: F401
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
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        try:
            return selftest()
        except Exception:
            (Path.home() / "officestudio_selftest_error.txt").write_text(traceback.format_exc(), "utf-8")
            return 3
    from . import tools_convert, tools_pdf, tools_ai, tools_office  # noqa: F401  (регистрация инструментов)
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
    return app.exec()
