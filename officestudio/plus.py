"""Удобства и «вау-эффекты»: звуки, конфетти, переходы окон, заставка, тур, вставка из буфера,
подсказки по файлу, статистика, избранное и свои цепочки."""
from __future__ import annotations

import json
import math
import os
import random
import struct
import sys
import time
import wave
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QSplashScreen, QVBoxLayout, QWidget,
)

from .core import APP_NAME, APP_VERSION, TOOLS, app_data_dir, get_setting, set_setting

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif"}


# ============================================================== звуки

def _synth(path: Path, notes: list[tuple[float, float, float]], vol: float = 0.25):
    """notes: (частота, длительность, пауза). Мягкие тоны с плавным затуханием."""
    rate = 44100
    frames = bytearray()
    for f, dur, gap in notes:
        n = int(rate * dur)
        for i in range(n):
            env = min(1.0, i / (rate * 0.006)) * math.exp(-4.5 * i / n)
            v = math.sin(2 * math.pi * f * i / rate) * 0.75 + math.sin(4 * math.pi * f * i / rate) * 0.25
            frames += struct.pack("<h", int(32767 * vol * env * v))
        frames += b"\x00\x00" * int(rate * gap)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


SOUNDS = {
    "click": [(1320, 0.035, 0)],
    "open": [(660, 0.06, 0.0), (990, 0.08, 0)],
    "success": [(784, 0.09, 0.02), (988, 0.09, 0.02), (1319, 0.18, 0)],
    "error": [(330, 0.12, 0.03), (262, 0.2, 0)],
}


def sounds_on() -> bool:
    return bool(get_setting("sounds", True))


def play(name: str) -> None:
    """Тихий звук интерфейса. Работает на Windows, на других системах молчит."""
    if not sounds_on() or sys.platform != "win32" or name not in SOUNDS:
        return
    try:
        import winsound
        d = app_data_dir() / "sounds"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{name}.wav"
        if not f.exists():
            _synth(f, SOUNDS[name], 0.18 if name == "click" else 0.25)
        winsound.PlaySound(str(f), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        pass


# ============================================================== конфетти и галочка

class Celebrate(QWidget):
    """Конфетти и большая галочка поверх окна, когда задача выполнена."""

    def __init__(self, host: QWidget, text: str = "Готово!"):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.text = text
        self.setGeometry(host.rect())
        rnd = random.Random()
        W = max(200, host.width())
        cols = ["#f43f5e", "#f59e0b", "#22c55e", "#06b6d4", "#6366f1", "#a855f7", "#ec4899", "#fde047"]
        self.parts = [[rnd.uniform(0, W), rnd.uniform(-120, -10), rnd.uniform(-60, 60), rnd.uniform(80, 260),
                       rnd.uniform(0, 360), rnd.uniform(-400, 400), QColor(rnd.choice(cols)), rnd.uniform(5, 10)]
                      for _ in range(90)]
        self.t0 = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)
        self.show()
        self.raise_()

    def _tick(self):
        if time.perf_counter() - self.t0 > 2.2:
            self.timer.stop()
            self.deleteLater()
            return
        self.update()

    def paintEvent(self, e):
        t = time.perf_counter() - self.t0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fade = max(0.0, min(1.0, (2.2 - t) / 0.5))
        p.setOpacity(fade)
        for x, y, vx, vy, rot, vr, col, s in self.parts:
            px = x + vx * t + 18 * math.sin(t * 4 + x)
            py = y + vy * t + 160 * t * t
            p.save()
            p.translate(px, py)
            p.rotate(rot + vr * t)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRect(QRectF(-s / 2, -s / 4, s, s / 2))
            p.restore()
        # галочка в круге
        c = QPointF(self.width() / 2, self.height() / 2)
        k = min(1.0, t / 0.35)
        pop = 1 + 0.15 * math.sin(min(1.0, t / 0.5) * math.pi)
        R = 56 * pop
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(34, 197, 94, int(230 * k)))
        p.drawEllipse(c, R * k, R * k)
        if t > 0.2:
            u = min(1.0, (t - 0.2) / 0.35)
            path = QPainterPath()
            a, b, d = QPointF(c.x() - R * 0.42, c.y() + 2), QPointF(c.x() - R * 0.1, c.y() + R * 0.32), \
                QPointF(c.x() + R * 0.45, c.y() - R * 0.3)
            path.moveTo(a)
            if u < 0.4:
                path.lineTo(a + (b - a) * (u / 0.4))
            else:
                path.lineTo(b)
                path.lineTo(b + (d - b) * ((u - 0.4) / 0.6))
            p.setPen(QPen(QColor("white"), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        if t > 0.45 and self.text:
            f = QFont()
            f.setPixelSize(22)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(QRectF(0, c.y() + R + 8, self.width(), 34), Qt.AlignCenter, self.text)


def celebrate(host: QWidget, text: str = "Готово!") -> None:
    if not get_setting("fx_confetti", True) or host is None:
        return
    try:
        target = host.centralWidget() if hasattr(host, "centralWidget") and host.centralWidget() else host
        Celebrate(target if target.width() > 100 else host, text)
    except Exception:
        pass
    play("success")


# ============================================================== переходы окон

class _Morph(QWidget):
    """Цветная карточка, которая «вырастает» из плитки в окно функции."""

    def __init__(self, c1: QColor, c2: QColor):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.c1, self.c2 = c1, c2

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, self.c1)
        g.setColorAt(1, self.c2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 22, 22)


_keep: list = []


def morph_open(win: QWidget, src: QRect | None, colors: tuple[QColor, QColor] | None) -> None:
    """Плитка плавно раскрывается в окно; окно проявляется."""
    if not get_setting("fx_transitions", True) or src is None or QGuiApplication.platformName() == "offscreen":
        win.show()
        return
    c1, c2 = colors or (QColor("#6366f1"), QColor("#a855f7"))
    m = _Morph(c1, c2)
    m.setGeometry(src)
    m.show()
    win.setWindowOpacity(0.0)
    win.show()
    dst = win.frameGeometry()
    a = QPropertyAnimation(m, b"geometry")
    a.setDuration(320)
    a.setStartValue(src)
    a.setEndValue(dst)
    a.setEasingCurve(QEasingCurve.OutCubic)
    f = QPropertyAnimation(win, b"windowOpacity")
    f.setDuration(220)
    f.setStartValue(0.0)
    f.setEndValue(1.0)

    def done():
        m.close()
        f.start()
    a.finished.connect(done)
    _keep.extend([m, a, f])
    f.finished.connect(lambda: [_keep.remove(x) for x in (m, a, f) if x in _keep])
    a.start()
    play("open")


def fade_close(win: QWidget, finish) -> None:
    """Окно плавно гаснет перед закрытием."""
    if not get_setting("fx_transitions", True) or QGuiApplication.platformName() == "offscreen":
        finish()
        return
    f = QPropertyAnimation(win, b"windowOpacity")
    f.setDuration(160)
    f.setStartValue(win.windowOpacity())
    f.setEndValue(0.0)
    f.finished.connect(finish)
    _keep.append(f)
    f.finished.connect(lambda: _keep.remove(f) if f in _keep else None)
    f.start()


# ============================================================== заставка

def make_splash() -> QSplashScreen:
    from .theme import accent, accent2
    W, H = 620, 340
    pm = QPixmap(W, H)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, W, H)
    g.setColorAt(0, QColor("#0b1020"))
    g.setColorAt(0.6, QColor("#151a3a"))
    g.setColorAt(1, QColor("#24123a"))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(QRectF(0, 0, W, H), 28, 28)
    rnd = random.Random(3)
    for _ in range(70):
        c = QColor(255, 255, 255, rnd.randint(30, 140))
        p.setBrush(c)
        r = rnd.uniform(0.8, 2.4)
        p.drawEllipse(QPointF(rnd.uniform(0, W), rnd.uniform(0, H)), r, r)
    lg = QLinearGradient(60, 0, 300, 0)
    lg.setColorAt(0, accent())
    lg.setColorAt(1, accent2())
    p.setBrush(lg)
    p.drawRoundedRect(QRectF(56, 92, 92, 112), 16, 16)
    p.setBrush(QColor(255, 255, 255, 220))
    for i in range(4):
        p.drawRoundedRect(QRectF(72, 116 + i * 18, 60 - (i % 2) * 18, 7), 3, 3)
    p.setBrush(QColor("#22c55e"))
    p.drawEllipse(QPointF(144, 196), 22, 22)
    f = QFont()
    f.setPixelSize(15)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("white"))
    p.drawText(QRectF(122, 184, 44, 24), Qt.AlignCenter, "ИИ")
    f.setPixelSize(44)
    p.setFont(f)
    tg = QLinearGradient(180, 0, 560, 0)
    tg.setColorAt(0, QColor("white"))
    tg.setColorAt(1, accent().lighter(150))
    p.setPen(QPen(tg, 1))
    p.drawText(QRectF(180, 100, 420, 60), Qt.AlignLeft | Qt.AlignVCenter, APP_NAME)
    f.setPixelSize(16)
    f.setBold(False)
    p.setFont(f)
    p.setPen(QColor(220, 225, 245))
    p.drawText(QRectF(182, 160, 420, 30), Qt.AlignLeft, "Всё для документов. С ИИ.")
    p.setPen(QColor(160, 168, 200))
    f.setPixelSize(12)
    p.setFont(f)
    p.drawText(QRectF(182, 186, 420, 24), Qt.AlignLeft, f"версия {APP_VERSION}")
    p.end()
    sp = QSplashScreen(pm, Qt.WindowStaysOnTopHint)
    sp.setAttribute(Qt.WA_TranslucentBackground, True)
    return sp


def splash_message(sp: QSplashScreen, text: str) -> None:
    sp.showMessage("   " + text, Qt.AlignBottom | Qt.AlignLeft, QColor(200, 206, 235))
    QApplication.processEvents()


# ============================================================== тур по программе

class Tour(QWidget):
    """Короткий тур для новичка: затемнение, подсветка нужного места и подсказка."""
    finished = Signal()

    def __init__(self, main: QWidget, steps: list[tuple[QWidget | None, str, str]]):
        super().__init__(main)
        self.main = main
        self.steps = [s for s in steps if s[0] is None or s[0].isVisible()]
        self.i = 0
        self.setGeometry(main.rect())
        self.box = QWidget(self)
        self.box.setObjectName("tourBox")
        self.box.setStyleSheet("#tourBox { background: rgba(20,24,48,0.97); border: 1px solid rgba(255,255,255,0.18);"
                               " border-radius: 16px; } QLabel { color: white; background: transparent; }")
        lay = QVBoxLayout(self.box)
        lay.setContentsMargins(18, 14, 18, 14)
        self.title = QLabel()
        f = self.title.font()
        f.setPointSize(13)
        f.setBold(True)
        self.title.setFont(f)
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.count = QLabel()
        self.count.setStyleSheet("color: #aab1d6;")
        row = QHBoxLayout()
        row.addWidget(self.count)
        row.addStretch(1)
        skip = QPushButton("Пропустить")
        skip.clicked.connect(self.close_tour)
        self.next_btn = QPushButton("Далее →")
        self.next_btn.setObjectName("primary")
        self.next_btn.clicked.connect(self.next)
        row.addWidget(skip)
        row.addWidget(self.next_btn)
        lay.addWidget(self.title)
        lay.addWidget(self.body)
        lay.addLayout(row)
        self.box.setFixedWidth(380)
        self.show()
        self.raise_()
        self._place()

    def target_rect(self) -> QRectF | None:
        w = self.steps[self.i][0]
        if w is None:
            return None
        tl = w.mapTo(self.main, w.rect().topLeft())
        return QRectF(tl.x() - 8, tl.y() - 8, w.width() + 16, w.height() + 16)

    def _place(self):
        _, title, body = self.steps[self.i]
        self.title.setText(title)
        self.body.setText(body)
        self.count.setText(f"{self.i + 1} из {len(self.steps)}")
        self.next_btn.setText("Начать работу" if self.i == len(self.steps) - 1 else "Далее →")
        self.box.adjustSize()
        r = self.target_rect()
        if r is None:
            self.box.move((self.width() - self.box.width()) // 2, (self.height() - self.box.height()) // 2)
        else:
            x = int(min(max(16, r.left()), self.width() - self.box.width() - 16))
            y = int(r.bottom() + 14)
            if y + self.box.height() > self.height() - 16:
                y = int(max(16, r.top() - self.box.height() - 14))
            self.box.move(x, y)
        self.update()

    def next(self):
        play("click")
        if self.i >= len(self.steps) - 1:
            self.close_tour()
            return
        self.i += 1
        self._place()

    def close_tour(self):
        set_setting("tour_done", True)
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def resizeEvent(self, e):
        self._place()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        r = self.target_rect()
        if r is not None:
            hole = QPainterPath()
            hole.addRoundedRect(r, 18, 18)
            path = path.subtracted(hole)
        p.fillPath(path, QColor(5, 8, 20, 175))
        if r is not None:
            from .theme import accent
            p.setPen(QPen(accent(), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 18, 18)


# ============================================================== вставка из буфера обмена (Ctrl+V)

def clipboard_paths() -> list[str]:
    """Файлы из буфера обмена: скопированные в проводнике, путь текстом или картинка (скриншот)."""
    cb = QApplication.clipboard()
    md = cb.mimeData()
    out: list[str] = []
    if md is None:
        return out
    if md.hasUrls():
        out = [u.toLocalFile() for u in md.urls() if u.isLocalFile() and Path(u.toLocalFile()).exists()]
    if not out and md.hasImage():
        img = cb.image()
        if not img.isNull():
            d = app_data_dir() / "вставленное"
            d.mkdir(parents=True, exist_ok=True)
            f = d / f"скриншот {datetime.now():%Y-%m-%d %H-%M-%S}.png"
            img.save(str(f), "PNG")
            out = [str(f)]
    if not out and md.hasText():
        for line in md.text().splitlines():
            line = line.strip().strip('"')
            if line and len(line) < 400 and Path(line).exists():
                out.append(line)
    return out


# ============================================================== подсказки по файлу

SUGGEST = {
    ".pdf": ["pdf_compress", "pdf_to_word", "ocr", "pdf_editor", "pdf_merge"],
    ".docx": ["office_to_pdf", "ai_text", "word_editor"], ".doc": ["office_to_pdf", "office_any", "ai_text"],
    ".odt": ["office_to_pdf", "office_any", "ai_text"], ".rtf": ["office_to_pdf", "office_any", "ai_text"],
    ".xlsx": ["sheet_editor", "office_to_pdf", "slides_from_table"], ".xls": ["office_any", "office_to_pdf", "sheet_editor"],
    ".csv": ["sheet_editor", "excel_csv", "labels"],
    ".pptx": ["office_to_pdf", "slides_export", "slides_editor"], ".ppt": ["office_to_pdf", "office_any", "slides_editor"],
    ".txt": ["txt_to_word", "ai_text", "word_editor"], ".md": ["txt_to_word", "ai_text", "word_editor"],
}
for _e in IMG_EXT:
    SUGGEST[_e] = ["images_to_pdf", "ocr", "img_bg_remove", "img_compress", "ai_text"]
for _e in (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz"):
    SUGGEST[_e] = ["archive_extract", "file_decrypt", "files_dupes"]
for _e in (".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".m4v"):
    SUGGEST[_e] = ["media_compress", "media_convert", "audio_transcribe"]
for _e in (".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac", ".amr"):
    SUGGEST[_e] = ["audio_transcribe", "media_convert", "media_trim"]
for _e in (".epub", ".fb2", ".mobi", ".azw3"):
    SUGGEST[_e] = ["ebook_reader", "ebook_convert", "tts"]
SUGGEST[".json"] = ["data_convert", "sheet_editor", "ai_text"]
SUGGEST[".xml"] = ["data_convert", "ai_text", "to_txt"]
SUGGEST[".csv"] = ["sheet_editor", "data_clean", "data_convert"]
SUGGEST[".xlsx"] = ["sheet_editor", "data_clean", "office_to_pdf"]


def suggestions(files: list[str], n: int = 3) -> list[str]:
    """Три самых полезных действия для брошенных файлов."""
    if not files:
        return []
    exts = [Path(f).suffix.lower() for f in files]
    if len(files) > 1 and all(e == ".pdf" for e in exts):
        base = ["pdf_merge", "pdf_compress", "pdf_to_word"]
    elif len(files) > 1 and all(e in IMG_EXT for e in exts):
        base = ["images_to_pdf", "img_compress", "files_rename"]
    elif len(files) == 2 and exts[0] == exts[1] and exts[0] in (".docx", ".pdf", ".txt", ".doc", ".odt"):
        base = ["compare_docs", "pdf_merge" if exts[0] == ".pdf" else "office_to_pdf", "text_similarity"]
    elif len(files) == 2 and all(e in (".xlsx", ".xls", ".csv") for e in exts):
        base = ["compare_sheets", "data_merge", "sheet_editor"]
    elif len(files) > 2 and len(set(exts)) > 1:
        base = ["archive_make", "files_sort", "files_dupes"]
    else:
        base = SUGGEST.get(exts[0], ["ai_text", "office_to_pdf", "to_txt"])
    out = []
    for tid in base:
        t = TOOLS.get(tid)
        if t is not None and tid not in out:
            out.append(tid)
    return out[:n]


SHORT = {"media_compress": "Сжать видео", "media_convert": "В другой формат", "audio_transcribe": "В текст",
         "media_trim": "Обрезать", "ebook_reader": "Читать", "ebook_convert": "В PDF или Word", "tts": "Озвучить",
         "spell_check": "Проверить ошибки", "doc_translate": "Перевести",
         "archive_extract": "Распаковать", "file_decrypt": "Ввести пароль", "files_dupes": "Найти дубли",
         "data_convert": "В другой формат", "data_clean": "Почистить", "compare_docs": "Сравнить",
         "compare_sheets": "Сравнить", "data_merge": "Объединить", "text_similarity": "Найти совпадения",
         "archive_make": "Упаковать в ZIP", "files_sort": "Разложить по папкам", "files_rename": "Переименовать",
         "pdf_compress": "Сжать", "pdf_to_word": "В Word", "ocr": "Распознать текст", "pdf_editor": "Редактировать",
         "pdf_merge": "Склеить в один", "office_to_pdf": "В PDF", "ai_text": "Пересказать с ИИ",
         "word_editor": "Открыть и править", "office_any": "В другой формат", "sheet_editor": "Открыть таблицу",
         "slides_from_table": "Презентация из таблицы", "excel_csv": "В CSV/Excel", "labels": "Этикетки",
         "slides_export": "В картинки/видео", "slides_editor": "Открыть слайды", "txt_to_word": "В Word",
         "images_to_pdf": "В PDF", "img_bg_remove": "Убрать фон", "img_compress": "Сжать", "to_txt": "В текст"}


# ============================================================== статистика

def _stats_file() -> Path:
    return app_data_dir() / "stats.json"


def _size(paths) -> int:
    tot = 0
    for p in paths or []:
        try:
            pp = Path(p)
            tot += pp.stat().st_size if pp.is_file() else 0
        except Exception:
            pass
    return tot


def record(tid: str, files: list[str], outs: list[str], seconds: float = 0.0) -> None:
    try:
        f = _stats_file()
        data = json.loads(f.read_text("utf-8")) if f.exists() else []
        data.append({"t": time.time(), "tool": tid, "n": len(files or []), "in": _size(files), "out": _size(outs),
                     "outs": len(outs or []), "sec": round(seconds, 1)})
        f.write_text(json.dumps(data[-5000:], ensure_ascii=False), "utf-8")
    except Exception:
        pass


def load_stats() -> list[dict]:
    try:
        return json.loads(_stats_file().read_text("utf-8"))
    except Exception:
        return []


SHRINK = {"pdf_compress", "img_compress", "img_resize", "img_convert"}


class StatsWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"📊 Статистика — {APP_NAME}")
        self.resize(900, 620)
        self.data = load_stats()
        lay = QVBoxLayout(self)
        h = QLabel("📊 Статистика")
        h.setObjectName("h1")
        lay.addWidget(h)
        n_files = sum(d.get("n", 0) for d in self.data)
        saved = sum(max(0, d["in"] - d["out"]) for d in self.data if d.get("tool") in SHRINK)
        # грубо: каждое действие экономит ~2 минуты ручной работы
        minutes = len(self.data) * 2
        row = QHBoxLayout()
        for big, small in ((f"{len(self.data)}", "запусков"), (f"{n_files}", "файлов обработано"),
                           (_mb(saved), "места сэкономлено"), (f"≈ {minutes // 60} ч {minutes % 60} мин", "времени сбережено")):
            card = QWidget()
            card.setObjectName("statCard")
            card.setStyleSheet("#statCard { background: rgba(127,127,160,0.12); border: 1px solid rgba(127,127,160,0.25);"
                               " border-radius: 16px; }")
            cl = QVBoxLayout(card)
            b = QLabel(big)
            f = b.font()
            f.setPointSize(20)
            f.setBold(True)
            b.setFont(f)
            cl.addWidget(b)
            s = QLabel(small)
            s.setObjectName("muted")
            cl.addWidget(s)
            row.addWidget(card)
        lay.addLayout(row)
        self.chart = _Chart(self.data)
        lay.addWidget(self.chart, 1)
        if not self.data:
            e = QLabel("Пока пусто: запусти любую функцию, и здесь появятся графики.")
            e.setObjectName("muted")
            lay.addWidget(e)


def _mb(b: int) -> str:
    if b >= 1e9:
        return f"{b / 1e9:.1f} ГБ"
    if b >= 1e6:
        return f"{b / 1e6:.0f} МБ"
    return f"{b / 1e3:.0f} КБ"


class _Chart(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        self.setMinimumHeight(360)
        self.t0 = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._grow)
        self.timer.start(16)

    def _grow(self):
        if time.perf_counter() - self.t0 > 1.0:
            self.timer.stop()
        self.update()

    def paintEvent(self, e):
        from .fx import TILE_PALETTE, dark
        from .theme import accent, accent2
        k = min(1.0, (time.perf_counter() - self.t0) / 0.8)
        k = 1 - (1 - k) ** 3
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        txt = QColor(230, 232, 245) if dark() else QColor(30, 34, 56)
        mut = QColor(150, 156, 190)
        left = QRectF(10, 30, W * 0.56, H - 60)
        right = QRectF(W * 0.62, 30, W * 0.36, H - 60)
        f = QFont()
        f.setPixelSize(14)
        f.setBold(True)
        p.setFont(f)
        p.setPen(txt)
        p.drawText(QRectF(left.left(), 0, left.width(), 24), Qt.AlignLeft, "Файлы по дням (2 недели)")
        p.drawText(QRectF(right.left(), 0, right.width(), 24), Qt.AlignLeft, "Любимые функции")
        today = datetime.now().date()
        days = [today - timedelta(days=i) for i in range(13, -1, -1)]
        counts = []
        for d in days:
            counts.append(sum(x.get("n", 0) or 1 for x in self.data if datetime.fromtimestamp(x["t"]).date() == d))
        mx = max(counts + [1])
        bw = left.width() / len(days)
        f.setPixelSize(11)
        f.setBold(False)
        p.setFont(f)
        for i, (d, c) in enumerate(zip(days, counts)):
            h = (left.height() - 24) * c / mx * k
            r = QRectF(left.left() + i * bw + 4, left.bottom() - 20 - h, bw - 8, h)
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0, accent2())
            g.setColorAt(1, accent())
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(r, 6, 6)
            p.setPen(mut)
            p.drawText(QRectF(left.left() + i * bw, left.bottom() - 18, bw, 16), Qt.AlignCenter, d.strftime("%d"))
            if c:
                p.setPen(txt)
                p.drawText(QRectF(r.left() - 4, r.top() - 16, r.width() + 8, 14), Qt.AlignCenter, str(c))
        by: dict[str, int] = {}
        for x in self.data:
            by[x["tool"]] = by.get(x["tool"], 0) + 1
        top = sorted(by.items(), key=lambda kv: -kv[1])[:7]
        if top:
            m2 = top[0][1]
            rh = min(42, right.height() / max(1, len(top)))
            for i, (tid, c) in enumerate(top):
                t = TOOLS.get(tid)
                name = t.title if t else tid
                y = right.top() + i * rh
                p.setPen(txt)
                p.drawText(QRectF(right.left(), y, right.width(), 16), Qt.AlignLeft, f"{name} — {c}")
                c1, c2 = TILE_PALETTE[i % len(TILE_PALETTE)]
                g = QLinearGradient(right.left(), 0, right.right(), 0)
                g.setColorAt(0, QColor(c1))
                g.setColorAt(1, QColor(c2))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(QRectF(right.left(), y + 18, right.width() * c / m2 * k, rh - 24), 5, 5)


# ============================================================== избранное и свои цепочки

def favorites() -> list[str]:
    return [t for t in (get_setting("favorites", []) or []) if t in TOOLS]


def toggle_favorite(tid: str) -> bool:
    fav = favorites()
    if tid in fav:
        fav.remove(tid)
        on = False
    else:
        fav.append(tid)
        on = True
    set_setting("favorites", fav)
    return on


def chains() -> list[dict]:
    return [c for c in (get_setting("chains", []) or []) if isinstance(c, dict) and c.get("steps")]


def save_chain(name: str, plan: dict) -> None:
    cs = [c for c in chains() if c.get("name") != name]
    cs.append({"name": name, "steps": plan.get("steps", []), "say": plan.get("say", name)})
    set_setting("chains", cs)


def delete_chain(name: str) -> None:
    set_setting("chains", [c for c in chains() if c.get("name") != name])
