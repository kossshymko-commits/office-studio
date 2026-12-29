"""Связь с Windows: значок в трее, горячая клавиша, запуск из меню проводника, папки-наблюдатели,
автообновление."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .core import APP_NAME, APP_VERSION, TOOLS, app_data_dir, get_setting, resource_dir, set_setting

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif"}
OFFICE_EXT = {".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".txt", ".csv", ".html", ".htm"}


# ============================================================== действия из меню проводника

ACTIONS = {
    "topdf": "В PDF", "compress": "Сжать", "ocr": "Распознать текст", "toword": "PDF → Word",
    "bgremove": "Убрать фон", "ask": "Спросить ИИ", "open": "Открыть в Office Studio",
    "zip": "Упаковать в ZIP", "unzip": "Распаковать здесь", "lock": "Зашифровать паролем",
    "clean": "Очистить скрытые данные",
}
ARC_EXT = {".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz"}


def tool_for_action(action: str, files: list[str]) -> str | None:
    exts = {Path(f).suffix.lower() for f in files}
    if action == "topdf":
        if exts and exts <= IMG_EXT:
            return "images_to_pdf"
        if exts & OFFICE_EXT:
            return "office_to_pdf"
        return None
    if action == "compress":
        if exts == {".pdf"}:
            return "pdf_compress"
        if exts and exts <= IMG_EXT:
            return "img_compress"
        return None
    if action == "ocr":
        return "ocr" if exts and exts <= (IMG_EXT | {".pdf"}) else None
    if action == "toword":
        return "pdf_to_word" if exts == {".pdf"} else ("txt_to_word" if exts <= {".txt", ".md"} else None)
    if action == "bgremove":
        return "img_bg_remove" if exts and exts <= IMG_EXT else None
    if action == "zip":
        return "archive_make" if files else None
    if action == "unzip":
        return "archive_extract" if exts and exts <= ARC_EXT else None
    if action == "lock":
        return "file_encrypt" if files else None
    if action == "clean":
        return "meta_clean" if exts and exts <= (IMG_EXT | {".pdf", ".docx", ".xlsx", ".pptx", ".docm", ".xlsm",
                                                             ".heic", ".heif"}) else None
    return None


def parse_cli(argv: list[str]) -> tuple[str, list[str]]:
    """--run <действие> файлы… → (действие, файлы). Без --run — просто файлы."""
    if "--run" in argv:
        i = argv.index("--run")
        action = argv[i + 1] if len(argv) > i + 1 else "open"
        files = [a for a in argv[i + 2:] if Path(a).exists()]
        return action, files
    return "open", [a for a in argv[1:] if not a.startswith("--") and Path(a).exists()]


# ============================================================== значок в трее

class Tray(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        icon = QIcon(str(resource_dir() / "assets" / "icon.ico"))
        self.icon = QSystemTrayIcon(icon if not icon.isNull() else QApplication.windowIcon(), main)
        self.icon.setToolTip(f"{APP_NAME} — Win+Shift+O")
        m = QMenu()
        for text, fn in (("Открыть Office Studio", self.show_main), ("✨ Спросить ИИ…", self.ask),
                         ("📊 Статистика", lambda: main.open_stats()), ("⚙ Настройки", lambda: main.open_settings())):
            a = QAction(text, m)
            a.triggered.connect(fn)
            m.addAction(a)
        m.addSeparator()
        q = QAction("Выйти", m)
        q.triggered.connect(self.quit)
        m.addAction(q)
        self.menu = m
        self.icon.setContextMenu(m)
        self.icon.activated.connect(lambda r: self.show_main() if r in (QSystemTrayIcon.Trigger,
                                                                         QSystemTrayIcon.DoubleClick) else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.icon.show()

    def show_main(self):
        self.main.showNormal()
        self.main.raise_()
        self.main.activateWindow()

    def ask(self):
        self.show_main()
        self.main.aibar.edit.setFocus()

    def quit(self):
        self.main.really_quit = True
        QApplication.instance().quit()

    def note(self, text: str):
        if self.icon.isVisible():
            self.icon.showMessage(APP_NAME, text, QSystemTrayIcon.Information, 4000)


# ============================================================== горячая клавиша Win+Shift+O

class HotKey(QAbstractNativeEventFilter):
    """Системная горячая клавиша Windows: работает, даже когда программа свёрнута в трей."""
    WM_HOTKEY = 0x0312

    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.ok = False
        if sys.platform != "win32":
            return
        try:
            import ctypes
            MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x4, 0x8, 0x4000
            self.ok = bool(ctypes.windll.user32.RegisterHotKey(None, 0x0A51, MOD_WIN | MOD_SHIFT | MOD_NOREPEAT, ord("O")))
            if self.ok:
                QApplication.instance().installNativeEventFilter(self)
        except Exception:
            self.ok = False

    def nativeEventFilter(self, etype, message):
        try:
            if etype in (b"windows_generic_MSG", "windows_generic_MSG"):
                import ctypes
                from ctypes import wintypes
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == self.WM_HOTKEY and msg.wParam == 0x0A51:
                    QTimer.singleShot(0, self.callback)
                    return True, 0
        except Exception:
            pass
        return False, 0

    def release(self):
        if self.ok and sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.UnregisterHotKey(None, 0x0A51)
            except Exception:
                pass


# ============================================================== папки-наблюдатели

class FolderWatcher(QObject):
    """Следит за папками: новый файл → нужная функция сама обрабатывает его, результат — в подпапку «Готово»."""
    processed = Signal(str, list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.scan)
        self.sizes: dict[str, int] = {}
        self.busy = False
        self._worker = None
        self.timer.start(4000)

    @staticmethod
    def rules() -> list[dict]:
        return [r for r in (get_setting("watch", []) or []) if r.get("folder") and r.get("tool") in TOOLS]

    def _done_file(self) -> Path:
        return app_data_dir() / "watch_done.json"

    def _done(self) -> set[str]:
        try:
            return set(json.loads(self._done_file().read_text("utf-8")))
        except Exception:
            return set()

    def _mark(self, path: str):
        d = self._done()
        d.add(path)
        self._done_file().write_text(json.dumps(sorted(d)[-20000:], ensure_ascii=False), "utf-8")

    def scan(self):
        if self.busy:
            return
        done = self._done()
        for rule in self.rules():
            if not rule.get("enabled", True):
                continue
            folder = Path(rule["folder"])
            if not folder.is_dir():
                continue
            t = TOOLS[rule["tool"]]
            accepts = set(t.inputs.split()) if t.inputs != "*" else None
            since = float(rule.get("since", 0))
            for f in sorted(folder.iterdir()):
                if not f.is_file() or f.name.startswith(("~", ".")) or str(f) in done:
                    continue
                if accepts and f.suffix.lower() not in accepts:
                    continue
                try:
                    st = f.stat()
                except OSError:
                    continue
                if st.st_mtime < since:
                    continue
                key = str(f)
                if self.sizes.get(key) != st.st_size:        # ждём, пока файл докопируется
                    self.sizes[key] = st.st_size
                    continue
                self.run(rule, key)
                return

    def run(self, rule: dict, path: str):
        from .core import RunContext, coerce_params
        from .gui import Worker
        t = TOOLS[rule["tool"]]
        out = Path(rule["folder"]) / "Готово"
        out.mkdir(exist_ok=True)
        self.busy = True
        self._mark(path)
        w = Worker(lambda: t.run(RunContext([path], coerce_params(t, rule.get("params") or {}), outdir=str(out),
                                            log=lambda m: None)))
        tid = rule["tool"]
        w.done.connect(lambda outs: self._finish(tid, path, outs or []))
        w.failed.connect(lambda m: self._finish(tid, path, []))
        self._worker = w
        w.start()

    def _finish(self, tid, path, outs):
        self.busy = False
        from . import plus
        plus.record(tid, [path], outs)
        self.processed.emit(path, outs)


# ============================================================== автообновление

UPDATE_REPO = "kossshymko-commits/office-studio"


def _ver(v: str) -> tuple:
    return tuple(int(x) for x in "".join(ch for ch in v if ch.isdigit() or ch == ".").split(".") if x.isdigit())


def latest_release() -> dict | None:
    """Последняя версия на странице Releases. Работает, если выпуски открыты для скачивания."""
    repo = get_setting("update_repo", "") or UPDATE_REPO
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "OfficeStudio-updater"})
    import ssl
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    tag = str(data.get("tag_name", "")).lstrip("v")
    assets = [a for a in data.get("assets", []) if a.get("name", "").startswith("OfficeStudio-Setup")]
    if not tag or not assets:
        return None
    return {"version": tag, "assets": assets, "notes": data.get("body", "")}


def newer_available() -> dict | None:
    rel = latest_release()
    if rel and _ver(rel["version"]) > _ver(APP_VERSION):
        return rel
    return None


def download_update(rel: dict, progress=None, cancel=None) -> Path:
    """Скачивает все части установщика в одну папку и возвращает путь к OfficeStudio-Setup.exe."""
    import ssl
    d = Path(tempfile.gettempdir()) / f"OfficeStudio-update-{rel['version']}"
    d.mkdir(exist_ok=True)
    total = sum(a.get("size", 0) for a in rel["assets"]) or 1
    got = 0
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    for a in rel["assets"]:
        dst = d / a["name"]
        if dst.exists() and dst.stat().st_size == a.get("size"):
            got += a.get("size", 0)
            continue
        req = urllib.request.Request(a["browser_download_url"], headers={"User-Agent": "OfficeStudio-updater"})
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r, open(dst, "wb") as f:
            while True:
                if cancel is not None and cancel.is_set():
                    raise RuntimeError("Скачивание отменено.")
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total)
    exe = d / "OfficeStudio-Setup.exe"
    if not exe.exists():
        raise RuntimeError("В обновлении нет установщика.")
    return exe


def run_installer(exe: Path) -> None:
    import subprocess
    subprocess.Popen([str(exe), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                     cwd=str(exe.parent), creationflags=0x00000008 if os.name == "nt" else 0)  # DETACHED_PROCESS
