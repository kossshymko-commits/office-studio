"""Этап 4: окна «Поиск по компьютеру», «Очередь задач» (пакетный режим), «История и откат»."""
from __future__ import annotations

import html
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSplitter, QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from . import ai, history, share
from .core import APP_NAME, TOOLS, RunContext, app_data_dir, coerce_params, get_setting, set_setting
from .gui import AIBar, FileList, Worker, info, open_path

FIND_TYPES = {
    "Word": ".docx .docm .doc .odt .rtf",
    "Excel": ".xlsx .xlsm .xls .ods .csv",
    "PDF": ".pdf",
    "Текст": ".txt .md .html .htm .json .xml .log",
    "Презентации": ".pptx .ppt .odp",
    "Сканы и фото (распознавать, медленно)": ".jpg .jpeg .png .tif .tiff .bmp .webp .heic",
}
SKIP_DIRS = {"$recycle.bin", "windows", "program files", "program files (x86)", "programdata", "appdata",
             "node_modules", ".git", "__pycache__", "system volume information"}
STOP = set("найди найти ищу поиск где файл файлы документ документы про о об в во на с со и для по все мой мои "
           "который которые с текстом слово слова есть был".split())


# ============================================================== кэш текста файлов

class TextCache:
    """Текст файлов хранится между поисками: второй поиск по той же папке почти мгновенный."""

    def __init__(self):
        self.path = app_data_dir() / "search_index.sqlite"
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS t (path TEXT PRIMARY KEY, mtime REAL, size INTEGER, txt TEXT)")
        self.db.commit()

    def get(self, p: Path) -> str | None:
        st = p.stat()
        with self.lock:
            row = self.db.execute("SELECT mtime, size, txt FROM t WHERE path=?", (str(p),)).fetchone()
        if row and abs(row[0] - st.st_mtime) < 1 and row[1] == st.st_size:
            return row[2]
        return None

    def put(self, p: Path, txt: str) -> None:
        st = p.stat()
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO t VALUES (?,?,?,?)", (str(p), st.st_mtime, st.st_size, txt))
            self.db.commit()

    def clear(self) -> None:
        with self.lock:
            self.db.execute("DELETE FROM t")
            self.db.commit()


_cache: TextCache | None = None


def cache() -> TextCache:
    global _cache
    if _cache is None:
        _cache = TextCache()
    return _cache


def file_text(p: Path, ocr: bool) -> str:
    c = cache()
    got = c.get(p)
    if got is not None:
        return got
    from .textio import extract_text
    ext = p.suffix.lower()
    txt = ""
    try:
        if ext in FIND_TYPES["Сканы и фото (распознавать, медленно)"].split():
            if ocr:
                txt = _ocr(p)
        else:
            txt = extract_text(str(p), 2_000_000)
            if ext == ".pdf" and ocr and len(re.sub(r"--- Страница \d+ ---|\s", "", txt)) < 20:
                txt = _ocr(p)          # скан без текстового слоя
    except Exception:
        txt = ""
    if txt or not ocr or ext not in (".pdf",):
        c.put(p, txt)
    return txt


def _ocr(p: Path) -> str:
    import pymupdf
    from .tools_scan import _pixmaps, tessdata_dir
    parts = []
    for k, (_, pix) in enumerate(_pixmaps(str(p), 200, "1-5" if p.suffix.lower() == ".pdf" else "")):
        b = pix.pdfocr_tobytes(language="rus+eng", tessdata=tessdata_dir())
        parts.append(pymupdf.open("pdf", b)[0].get_text())
    return "\n".join(parts)


def stems(words: list[str], fuzzy: bool) -> list[str]:
    out = []
    for w in words:
        w = w.lower().replace("ё", "е")
        if fuzzy and len(w) > 5:
            w = w[:max(4, len(w) - 3)]     # «договора», «договоров» → «догов…»
        elif fuzzy and len(w) > 4:
            w = w[:-1]
        out.append(w)
    return out


def match(text: str, query: str, mode: str, fuzzy: bool) -> list[tuple[int, int]]:
    """Места совпадений в тексте (начало, конец). Пусто — не подходит."""
    low = text.lower().replace("ё", "е")
    if mode == "Точная фраза":
        q = query.lower().replace("ё", "е").strip()
        return [(m.start(), m.end()) for m in re.finditer(re.escape(q), low)][:200] if q else []
    words = [w for w in re.findall(r"\w+", query) if w.lower() not in STOP] or re.findall(r"\w+", query)
    keys = stems(words, fuzzy)
    hits = []
    found = set()
    for k in keys:
        for m in re.finditer(r"\b" + re.escape(k), low):
            hits.append((m.start(), m.start() + max(len(k), len(re.match(r"\w*", low[m.start():]).group(0)))))
            found.add(k)
            if len(hits) > 300:
                break
    if not hits:
        return []
    if mode == "Все слова" and len(found) < len(set(keys)):
        return []
    return sorted(hits)


def snippets(text: str, spans: list[tuple[int, int]], n: int = 4) -> str:
    out, last = [], -1000
    for a, b in spans:
        if a < last + 120:
            continue
        s, e = max(0, a - 70), min(len(text), b + 90)
        frag = html.escape(text[s:a]) + "<b style='background:#fde047;color:#111'>" + html.escape(text[a:b]) + \
            "</b>" + html.escape(text[b:e])
        out.append(("…" if s else "") + re.sub(r"\s+", " ", frag) + ("…" if e < len(text) else ""))
        last = a
        if len(out) >= n:
            break
    return "<br><br>".join(out)


class SearchWindow(QMainWindow):
    def __init__(self, files=None, main=None):
        super().__init__()
        self.main = main
        self.setWindowTitle(f"🔎 Поиск по компьютеру — {APP_NAME}")
        self.resize(1150, 760)
        root = QWidget()
        lay = QVBoxLayout(root)
        h = QLabel("🔎 Поиск текста внутри файлов")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Ищет слова внутри Word, Excel, PDF, презентаций и текстов, а по желанию и в сканах и фото.")
        sub.setObjectName("sub")
        lay.addWidget(sub)
        self.aibar = AIBar("Опиши, что ищешь: «договор с Ромашкой за 2024», «счёт на 1500», «паспорт Иванова»")
        self.aibar.submitted.connect(self.ask_ai)
        lay.addWidget(self.aibar)
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Что найти: слова или фраза")
        self.query.returnPressed.connect(self.start)
        row.addWidget(self.query, 3)
        self.mode = QComboBox()
        self.mode.addItems(["Все слова", "Любое слово", "Точная фраза"])
        row.addWidget(self.mode)
        self.fuzzy = QCheckBox("Похожие формы слов")
        self.fuzzy.setChecked(True)
        self.fuzzy.setToolTip("«договор» найдёт и «договора», «договоров»")
        row.addWidget(self.fuzzy)
        self.go = QPushButton("🔎 Найти")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.start)
        row.addWidget(self.go)
        self.stop_btn = QPushButton("■ Стоп")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(lambda: self.worker and self.worker.cancel_event.set())
        row.addWidget(self.stop_btn)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Где:"))
        self.where = QLineEdit(get_setting("search_folder", "") or str(Path.home() / "Documents"))
        row2.addWidget(self.where, 3)
        b = QPushButton("Выбрать…")
        b.clicked.connect(self.pick)
        row2.addWidget(b)
        for text, path in (("Документы", Path.home() / "Documents"), ("Рабочий стол", Path.home() / "Desktop"),
                           ("Загрузки", Path.home() / "Downloads"), ("Весь профиль", Path.home())):
            q = QPushButton(text)
            q.clicked.connect(lambda _=False, p=path: self.where.setText(str(p)))
            row2.addWidget(q)
        lay.addLayout(row2)
        row3 = QHBoxLayout()
        self.types = {}
        for name in FIND_TYPES:
            cb = QCheckBox(name)
            cb.setChecked(not name.startswith("Сканы"))
            self.types[name] = cb
            row3.addWidget(cb)
        row3.addStretch(1)
        self.subdirs = QCheckBox("Во вложенных папках")
        self.subdirs.setChecked(True)
        row3.addWidget(self.subdirs)
        lay.addLayout(row3)
        self.bar = QProgressBar()
        self.bar.setMaximumHeight(8)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setObjectName("sub")
        lay.addWidget(self.status)
        split = QSplitter(Qt.Horizontal)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Файл", "Совпадений", "Изменён", "Папка"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSortingEnabled(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.itemSelectionChanged.connect(self.show_preview)
        self.tree.itemDoubleClicked.connect(lambda it, c: open_path(it.data(0, Qt.UserRole)))
        split.addWidget(self.tree)
        self.preview = QTextBrowser()
        split.addWidget(self.preview)
        split.setSizes([620, 480])
        lay.addWidget(split, 1)
        btns = QHBoxLayout()
        for text, fn in (("📂 Открыть", lambda: [open_path(p) for p in self.selected()[:5]]),
                         ("📁 Показать в папке", lambda: self.selected() and share.show_in_folder(self.selected()[0])),
                         ("🖨 Печать", lambda: share.print_files(self, self.selected())),
                         ("💾 Список в Excel", self.export),
                         ("🧹 Забыть сохранённый текст", self.reset_cache)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        sb = QPushButton("📤 Отправить")
        sb.setMenu(share.send_menu(self, self.selected))
        btns.insertWidget(3, sb)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.setCentralWidget(root)
        self.worker = None
        self.texts: dict[str, tuple[str, list]] = {}
        if files:
            d = Path(files[0])
            self.where.setText(str(d if d.is_dir() else d.parent))

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Где искать", self.where.text())
        if d:
            self.where.setText(d)

    def selected(self) -> list[str]:
        return [it.data(0, Qt.UserRole) for it in self.tree.selectedItems()]

    def ask_ai(self, text: str):
        """ИИ превращает просьбу в слова поиска и типы файлов."""
        def local():
            words = [w for w in re.findall(r"\w+", text) if w.lower() not in STOP]
            return {"words": words, "types": []}
        if not ai.is_configured():
            res = local()
            self._apply_ai(res)
            return
        self.aibar.busy(True)
        sysmsg = ("Пользователь ищет файл на компьютере. Выдели слова, которые наверняка есть ВНУТРИ нужного файла "
                  "(имена, названия, номера, суммы, ключевые слова), без служебных слов. Ответ JSON: "
                  '{"words": ["..."], "phrase": "", "types": ["Word","Excel","PDF","Текст","Презентации"]} — '
                  "types только если тип ясен из просьбы, иначе [].")
        w = Worker(ai.ask_json, sysmsg, text)
        w.done.connect(lambda r: (self.aibar.busy(False), self._apply_ai(r if isinstance(r, dict) else local())))
        w.failed.connect(lambda m: (self.aibar.busy(False), self._apply_ai(local())))
        self._aiw = w
        w.start()

    def _apply_ai(self, res: dict):
        words = [str(x) for x in (res.get("words") or []) if str(x).strip()]
        phrase = str(res.get("phrase") or "").strip()
        if phrase:
            self.query.setText(phrase)
            self.mode.setCurrentText("Точная фраза")
        elif words:
            self.query.setText(" ".join(words))
            self.mode.setCurrentText("Все слова")
        types = [t for t in (res.get("types") or []) if t in self.types]
        if types:
            for n, cb in self.types.items():
                cb.setChecked(n in types or (n.startswith("Сканы") and cb.isChecked()))
        self.aibar.say(f"Ищу: «{self.query.text()}»")
        self.start()

    def start(self):
        q = self.query.text().strip()
        if not q:
            info(self, "Впиши, что найти.")
            return
        root = Path(self.where.text().strip())
        if not root.is_dir():
            info(self, "Такой папки нет. Выбери, где искать.")
            return
        set_setting("search_folder", str(root))
        exts = set()
        for n, cb in self.types.items():
            if cb.isChecked():
                exts |= set(FIND_TYPES[n].split())
        ocr = self.types["Сканы и фото (распознавать, медленно)"].isChecked()
        mode, fuzzy, sub = self.mode.currentText(), self.fuzzy.isChecked(), self.subdirs.isChecked()
        self.tree.clear()
        self.texts.clear()
        self.preview.clear()
        self.go.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self._t0 = time.time()
        w = Worker(lambda: None)
        found = []

        def job():
            files = []
            if sub:
                for dp, dn, fn in os.walk(root):
                    dn[:] = [d for d in dn if d.lower() not in SKIP_DIRS and not d.startswith(".")]
                    files += [Path(dp) / f for f in fn if Path(f).suffix.lower() in exts and not f.startswith("~$")]
                    if w.cancel_event.is_set():
                        break
            else:
                files = [p for p in root.iterdir() if p.is_file() and p.suffix.lower() in exts]
            n = len(files)
            for i, p in enumerate(files):
                if w.cancel_event.is_set():
                    break
                if i % 5 == 0:
                    w.progress.emit(i, n)
                name_hit = match(p.name, q, mode, fuzzy)
                try:
                    txt = file_text(p, ocr)
                except Exception:
                    txt = ""
                spans = match(txt, q, mode, fuzzy)
                if spans or name_hit:
                    found.append(p)
                    w.log.emit("\x00" + str(p))
                    self.texts[str(p)] = (txt, spans)
            w.progress.emit(n, n)
            return n

        w.fn = job
        w.log.connect(self._hit)
        w.progress.connect(lambda i, n: (self.bar.setMaximum(max(1, n)), self.bar.setValue(i),
                                         self.status.setText(f"Просмотрено {i} из {n}…")))
        w.done.connect(lambda n: self._done(n, len(found)))
        w.failed.connect(lambda m: (self._done(0, len(found)), self.status.setText("✖ " + m.split("\n")[0])))
        self.worker = w
        w.start()

    def _hit(self, msg: str):
        if not msg.startswith("\x00"):
            return
        p = Path(msg[1:])
        _, spans = self.texts.get(str(p), ("", []))
        it = QTreeWidgetItem([p.name, "", datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                              str(p.parent)])
        it.setData(1, Qt.DisplayRole, len(spans))
        it.setData(0, Qt.UserRole, str(p))
        it.setToolTip(0, str(p))
        self.tree.addTopLevelItem(it)
        if self.tree.topLevelItemCount() == 1:
            self.tree.setCurrentItem(it)

    def _done(self, n: int, k: int):
        self.go.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.tree.sortItems(1, Qt.DescendingOrder)
        sec = time.time() - self._t0
        self.status.setText(f"Найдено: {k} из {n} файлов за {sec:.0f} с." if n else "Подходящих файлов в папке нет.")
        if k:
            from . import plus
            plus.play("done")

    def show_preview(self):
        sel = self.selected()
        if not sel:
            return
        txt, spans = self.texts.get(sel[0], ("", []))
        head = f"<h3>{html.escape(Path(sel[0]).name)}</h3><p style='color:#8a90a0'>{html.escape(sel[0])}</p>"
        self.preview.setHtml(head + (snippets(txt, spans) if spans else "<p>Совпало имя файла.</p>"))

    def export(self):
        from openpyxl import Workbook
        p, _ = QFileDialog.getSaveFileName(self, "Сохранить список", str(Path.home() / "Documents" / "Найдено.xlsx"),
                                           "Excel (*.xlsx)")
        if not p:
            return
        wb = Workbook()
        ws = wb.active
        ws.append(["Файл", "Совпадений", "Изменён", "Папка", "Путь"])
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            ws.append([it.text(0), it.data(1, Qt.DisplayRole), it.text(2), it.text(3), it.data(0, Qt.UserRole)])
        wb.save(p)
        open_path(p)

    def reset_cache(self):
        cache().clear()
        self.status.setText("Сохранённый текст файлов забыт: следующий поиск прочитает всё заново.")

    def closeEvent(self, e):
        if self.worker:
            self.worker.cancel_event.set()
        super().closeEvent(e)


# ============================================================== очередь задач

_queue_win = None


class QueueWindow(QMainWindow):
    """Очередь: задания из разных окон выполняются одно за другим, пока ты занят другим."""

    def __init__(self, files=None, main=None):
        super().__init__()
        global _queue_win
        _queue_win = self
        self.main = main
        self.setWindowTitle(f"⚙ Очередь задач — {APP_NAME}")
        self.resize(1000, 640)
        root = QWidget()
        lay = QVBoxLayout(root)
        h = QLabel("⚙ Пакетный режим: очередь задач")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Добавляй задания кнопкой «➕ В очередь» в любом окне функции или здесь: выбери действие и папку. "
                     "Всё выполнится по порядку.")
        sub.setObjectName("sub")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        row = QHBoxLayout()
        self.tool_box = QComboBox()
        for t in sorted(TOOLS.values(), key=lambda t: t.title):
            if t.window == "standard" and t.needs_files and t.confirm == "":
                self.tool_box.addItem(f"{t.emoji} {t.title}", t.tid)
        row.addWidget(QLabel("Действие:"))
        row.addWidget(self.tool_box, 2)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Папка (все подходящие файлы в ней)")
        row.addWidget(self.folder, 2)
        b = QPushButton("Папка…")
        b.clicked.connect(self.pick)
        row.addWidget(b)
        self.sub = QCheckBox("и вложенные")
        row.addWidget(self.sub)
        add = QPushButton("➕ Добавить")
        add.clicked.connect(self.add_folder_job)
        row.addWidget(add)
        lay.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["#", "Действие", "Файлов", "Состояние", "Результат"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(4, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        r2 = QHBoxLayout()
        self.run_btn = QPushButton("▶ Выполнить очередь")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self.run_all)
        r2.addWidget(self.run_btn)
        self.stop_btn = QPushButton("■ Остановить")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        r2.addWidget(self.stop_btn)
        for text, fn in (("✕ Убрать выбранное", self.remove), ("🧹 Убрать выполненные", self.clear_done),
                         ("📂 Открыть результат", self.open_result)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r2.addWidget(b)
        r2.addStretch(1)
        self.auto = QCheckBox("Запускать сразу при добавлении")
        self.auto.setChecked(bool(get_setting("queue_autorun", False)))
        self.auto.toggled.connect(lambda v: set_setting("queue_autorun", v))
        r2.addWidget(self.auto)
        lay.addLayout(r2)
        self.setCentralWidget(root)
        self.jobs: list[dict] = []
        self.running = False
        self.worker = None
        if files:
            d = Path(files[0])
            self.folder.setText(str(d if d.is_dir() else d.parent))

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Папка с файлами")
        if d:
            self.folder.setText(d)

    def add_job(self, tid: str, files: list[str], params: dict, outdir: str | None = None):
        t = TOOLS[tid]
        job = {"tid": tid, "files": [f for f in files if t.accepts(f)], "params": coerce_params(t, params),
               "outdir": outdir, "state": "ждёт", "outs": []}
        if not job["files"]:
            info(self, f"Для «{t.title}» нет подходящих файлов.")
            return
        self.jobs.append(job)
        it = QTreeWidgetItem([str(len(self.jobs)), f"{t.emoji} {t.title}", str(len(job["files"])), "⏳ ждёт", ""])
        job["item"] = it
        self.tree.addTopLevelItem(it)
        if self.auto.isChecked() and not self.running:
            QTimer.singleShot(200, self.run_all)

    def add_folder_job(self):
        d = Path(self.folder.text().strip())
        if not d.is_dir():
            info(self, "Выбери папку с файлами.")
            return
        tid = self.tool_box.currentData()
        it = d.rglob("*") if self.sub.isChecked() else d.iterdir()
        files = sorted(str(p) for p in it if p.is_file() and not p.name.startswith("~$"))
        from .core import default_params
        self.add_job(tid, files, default_params(TOOLS[tid]))

    def run_all(self):
        if self.running:
            return
        self.running = True
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self._next()

    def _next(self):
        job = next((j for j in self.jobs if j["state"] == "ждёт"), None)
        done = sum(1 for j in self.jobs if j["state"] != "ждёт")
        self.bar.setMaximum(max(1, len(self.jobs)))
        self.bar.setValue(done)
        if job is None or not self.running:
            self.running = False
            self.run_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            if job is None and self.jobs:
                from . import plus
                plus.celebrate(self, "Очередь выполнена")
                if self.main:
                    self.main.toast("⚙ Очередь задач выполнена")
            return
        t = TOOLS[job["tid"]]
        job["state"] = "идёт"
        job["item"].setText(3, "▶ выполняется")
        w = Worker(lambda: None)
        ctx = RunContext(job["files"], dict(job["params"]), outdir=job["outdir"], log=w.log.emit,
                         progress_cb=w.progress.emit, cancel_event=w.cancel_event)
        w.fn = lambda: t.run(ctx)

        def ok(outs):
            job["state"], job["outs"] = "готово", outs or []
            job["item"].setText(3, "✔ готово")
            job["item"].setText(4, f"{len(job['outs'])}: " + ", ".join(Path(o).name for o in job["outs"][:3]))
            history.record_run(t.tid, t.title, job["files"], job["outs"], ctx.moves)
            self._next()

        def bad(msg):
            job["state"] = "ошибка"
            job["item"].setText(3, "✖ ошибка")
            job["item"].setText(4, msg.split("\n")[0])
            self._next()

        w.done.connect(ok)
        w.failed.connect(bad)
        w.log.connect(lambda m: job["item"].setToolTip(4, m))
        self.worker = w
        w.start()

    def stop(self):
        self.running = False
        if self.worker:
            self.worker.cancel_event.set()

    def remove(self):
        for it in self.tree.selectedItems():
            job = next((j for j in self.jobs if j.get("item") is it), None)
            if job and job["state"] != "идёт":
                self.jobs.remove(job)
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(it))

    def clear_done(self):
        for job in [j for j in self.jobs if j["state"] in ("готово", "ошибка")]:
            self.jobs.remove(job)
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(job["item"]))

    def open_result(self):
        it = self.tree.currentItem()
        job = next((j for j in self.jobs if j.get("item") is it), None)
        if job and job["outs"]:
            o = job["outs"]
            open_path(o[0] if len(o) == 1 else str(Path(o[0]).parent))


def queue_window(main=None) -> QueueWindow:
    global _queue_win
    if _queue_win is None or not _queue_win.isVisible():
        _queue_win = QueueWindow([], main)
        if main:
            main.windows.append(_queue_win)
    _queue_win.show()
    _queue_win.raise_()
    return _queue_win


# ============================================================== история и откат

def _when(t: float) -> str:
    d = datetime.fromtimestamp(t)
    today = datetime.now().date()
    if d.date() == today:
        return "сегодня " + d.strftime("%H:%M")
    return d.strftime("%d.%m.%Y %H:%M")


class HistoryWindow(QMainWindow):
    def __init__(self, files=None, main=None):
        super().__init__()
        self.main = main
        self.setWindowTitle(f"↩ История и откат — {APP_NAME}")
        self.resize(1100, 700)
        root = QWidget()
        lay = QVBoxLayout(root)
        h = QLabel("↩ История и откат")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Всё, что делала программа, можно отменить: переименования и раскладка вернутся, новые файлы "
                     "уйдут в корзину Office Studio. Версии файлов сохраняются при каждом сохранении в редакторах.")
        sub.setObjectName("sub")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        # --- действия
        w1 = QWidget()
        l1 = QVBoxLayout(w1)
        self.runs = QTreeWidget()
        self.runs.setHeaderLabels(["Когда", "Действие", "Файлов на входе", "Результат", "Состояние"])
        self.runs.setRootIsDecorated(False)
        self.runs.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.runs.header().setSectionResizeMode(3, QHeaderView.Stretch)
        l1.addWidget(self.runs, 1)
        r1 = QHBoxLayout()
        b = QPushButton("↩ Отменить выбранное действие")
        b.setObjectName("primary")
        b.clicked.connect(self.undo)
        r1.addWidget(b)
        b = QPushButton("📂 Открыть результат")
        b.clicked.connect(self.open_run)
        r1.addWidget(b)
        r1.addStretch(1)
        l1.addLayout(r1)
        self.tabs.addTab(w1, "Действия")
        # --- корзина
        w2 = QWidget()
        l2 = QVBoxLayout(w2)
        self.trash = QTreeWidget()
        self.trash.setHeaderLabels(["Когда", "Файл", "Откуда", "Почему", "Размер"])
        self.trash.setRootIsDecorated(False)
        self.trash.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.trash.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.trash.header().setSectionResizeMode(2, QHeaderView.Stretch)
        l2.addWidget(self.trash, 1)
        r2 = QHBoxLayout()
        b = QPushButton("♻ Вернуть на место")
        b.setObjectName("primary")
        b.clicked.connect(self.restore)
        r2.addWidget(b)
        b = QPushButton("🗑 Очистить корзину")
        b.clicked.connect(self.empty)
        r2.addWidget(b)
        r2.addStretch(1)
        r2.addWidget(QLabel(f"Файлы в корзине хранятся {get_setting('trash_days', 30)} дней"))
        l2.addLayout(r2)
        self.tabs.addTab(w2, "Корзина Office Studio")
        # --- версии
        w3 = QWidget()
        l3 = QHBoxLayout(w3)
        self.vfiles = QTreeWidget()
        self.vfiles.setHeaderLabels(["Файл", "Версий", "Последняя"])
        self.vfiles.setRootIsDecorated(False)
        self.vfiles.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.vfiles.itemSelectionChanged.connect(self.load_versions)
        l3.addWidget(self.vfiles, 1)
        right = QVBoxLayout()
        self.vers = QTreeWidget()
        self.vers.setHeaderLabels(["Версия от", "Размер", "Заметка"])
        self.vers.setRootIsDecorated(False)
        right.addWidget(self.vers, 1)
        r3 = QHBoxLayout()
        for text, fn in (("👁 Открыть версию", self.open_version), ("↩ Вернуть эту версию", self.restore_version),
                         ("⚖ Сравнить с текущим", self.compare_version), ("➕ Сохранить версию файла…", self.add_version)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r3.addWidget(b)
        right.addLayout(r3)
        l3.addLayout(right, 1)
        self.tabs.addTab(w3, "Версии файлов")
        self.setCentralWidget(root)
        self.refresh()

    def refresh(self):
        self.runs.clear()
        for x in history.runs()[:300]:
            outs = x.get("outputs", [])
            state = "отменено" if x.get("undone") else ("можно отменить" if history.can_undo(x) else "")
            it = QTreeWidgetItem([_when(x["t"]), x.get("title", x["tool"]), str(len(x.get("inputs", []))),
                                  ", ".join(Path(o).name for o in outs[:4]) + (" …" if len(outs) > 4 else ""), state])
            it.setData(0, Qt.UserRole, x["id"])
            it.setData(1, Qt.UserRole, outs)
            self.runs.addTopLevelItem(it)
        self.trash.clear()
        for x in history.trash_items():
            it = QTreeWidgetItem([_when(x["t"]), x["name"], str(Path(x["orig"]).parent), x.get("reason", ""),
                                  f"{x.get('size', 0) / 1024:.0f} КБ"])
            it.setData(0, Qt.UserRole, x["id"])
            self.trash.addTopLevelItem(it)
        self.vfiles.clear()
        for x in history.all_versioned():
            it = QTreeWidgetItem([x["file"], str(x["count"]), _when(x["t"])])
            it.setData(0, Qt.UserRole, x["file"])
            self.vfiles.addTopLevelItem(it)

    def undo(self):
        it = self.runs.currentItem()
        if not it:
            return
        if QMessageBox.question(self, APP_NAME, f"Отменить «{it.text(1)}» ({it.text(0)})?") != QMessageBox.Yes:
            return
        n, problems = history.undo(it.data(0, Qt.UserRole))
        msg = f"Отменено. Возвращено и убрано файлов: {n}."
        if problems:
            msg += "\n\nНе получилось:\n" + "\n".join(problems[:10])
        info(self, msg)
        self.refresh()

    def open_run(self):
        it = self.runs.currentItem()
        outs = [o for o in (it.data(1, Qt.UserRole) if it else []) or [] if Path(o).exists()]
        if outs:
            open_path(outs[0] if len(outs) == 1 else str(Path(outs[0]).parent))

    def restore(self):
        done = []
        for it in self.trash.selectedItems():
            try:
                done.append(history.restore_trash(it.data(0, Qt.UserRole)))
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, str(e))
        if done:
            info(self, "Вернул на место:\n" + "\n".join(done[:10]))
        self.refresh()

    def empty(self):
        if QMessageBox.question(self, APP_NAME, "Удалить всё из корзины Office Studio насовсем?") == QMessageBox.Yes:
            history.empty_trash(0)
            self.refresh()

    def _vsel(self):
        it = self.vfiles.currentItem()
        v = self.vers.currentItem()
        return (it.data(0, Qt.UserRole) if it else None), (v.data(0, Qt.UserRole) if v else None)

    def load_versions(self):
        f, _ = self._vsel()
        self.vers.clear()
        if not f:
            return
        for x in history.versions(f):
            it = QTreeWidgetItem([_when(x["t"]), f"{x['size'] / 1024:.0f} КБ", x.get("note", "")])
            it.setData(0, Qt.UserRole, x["stored"])
            self.vers.addTopLevelItem(it)

    def open_version(self):
        _, v = self._vsel()
        if v:
            open_path(v)

    def restore_version(self):
        f, v = self._vsel()
        if not (f and v):
            return
        if QMessageBox.question(self, APP_NAME, f"Вернуть «{Path(f).name}» к версии от "
                                f"{self.vers.currentItem().text(0)}? Текущий вид сохранится как версия.") != QMessageBox.Yes:
            return
        history.restore_version(f, v)
        info(self, "Готово, файл возвращён к этой версии.")
        self.load_versions()

    def compare_version(self):
        f, v = self._vsel()
        if not (f and v):
            return
        if self.main:
            win = self.main.open_tool("compare_docs" if Path(f).suffix.lower() not in (".xlsx", ".xlsm", ".csv")
                                      else "compare_sheets", [v, f])
            if win is not None and hasattr(win, "run_tool"):
                QTimer.singleShot(300, win.run_tool)

    def add_version(self):
        p, _ = QFileDialog.getOpenFileName(self, "Какой файл запомнить")
        if p:
            history.snapshot(p, "сохранено вручную")
            self.refresh()
