"""Красота: живой фон, 3D-плитки с наклоном и своя анимация для каждой функции."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient, QTransform,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from .core import get_setting


def dark() -> bool:
    from .theme import is_dark
    return is_dark()


# ============================================================== общий таймер анимаций

class _Ticker(QObject):
    tick = Signal(float)

    def __init__(self):
        super().__init__()
        self.t0 = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(lambda: self.tick.emit(time.perf_counter() - self.t0))
        self.timer.start()


_ticker: _Ticker | None = None


def ticker() -> _Ticker:
    global _ticker
    if _ticker is None:
        _ticker = _Ticker()
    return _ticker


# ============================================================== цвета групп

GROUP_COLORS = {
    "convert": ("#5b8cff", "#8f6bff"), "pdf": ("#ff5c7a", "#ff9f43"), "aitext": ("#2fd6a0", "#4f7cff"),
    "word": ("#4f7cff", "#38bdf8"), "excel": ("#22c55e", "#a3e635"), "slides": ("#ff8a3d", "#ff4d8d"),
    "templates": ("#a78bfa", "#60a5fa"), "autofill": ("#14b8a6", "#22d3ee"), "ocr": ("#f472b6", "#a78bfa"),
    "images": ("#f59e0b", "#ef4444"), "files": ("#38bdf8", "#818cf8"), "ux": ("#94a3b8", "#cbd5e1"),
    "plugins": ("#c084fc", "#f472b6"),
}


TILE_PALETTE = [
    ("#6366F1", "#8B5CF6"), ("#0EA5E9", "#22D3EE"), ("#F43F5E", "#FB923C"), ("#10B981", "#84CC16"),
    ("#F59E0B", "#EF4444"), ("#8B5CF6", "#EC4899"), ("#14B8A6", "#3B82F6"), ("#EC4899", "#F97316"),
    ("#3B82F6", "#6366F1"), ("#22C55E", "#14B8A6"), ("#A855F7", "#6366F1"), ("#F97316", "#FACC15"),
    ("#06B6D4", "#10B981"), ("#E11D48", "#9333EA"), ("#0284C7", "#4F46E5"), ("#D946EF", "#F43F5E"),
    ("#0D9488", "#65A30D"), ("#7C3AED", "#2563EB"), ("#DB2777", "#7C3AED"), ("#EA580C", "#DC2626"),
    ("#059669", "#0891B2"), ("#4F46E5", "#0EA5E9"), ("#CA8A04", "#EA580C"), ("#BE185D", "#E11D48"),
    ("#0891B2", "#2563EB"), ("#65A30D", "#16A34A"), ("#9333EA", "#C026D3"), ("#2563EB", "#0D9488"),
    ("#DC2626", "#DB2777"), ("#16A34A", "#0284C7"), ("#C026D3", "#7C3AED"), ("#EA580C", "#F59E0B"),
]


def tile_colors(index: int) -> tuple[QColor, QColor]:
    a, b = TILE_PALETTE[index % len(TILE_PALETTE)]
    return QColor(a), QColor(b)


def group_colors(gid: str) -> tuple[QColor, QColor]:
    a, b = GROUP_COLORS.get(gid, ("#64748b", "#94a3b8"))
    return QColor(a), QColor(b)


# ============================================================== живой фон

class Aurora(QWidget):
    """Фон как у современных сайтов: плавающие цветные пятна, объёмные частицы-«созвездие», которые
    расступаются от мышки и тянутся к ней линиями, и мягкое пятно света за курсором."""

    N = 64

    def __init__(self, parent=None):
        super().__init__(parent)
        import random
        self.t = 0.0
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        ticker().tick.connect(self._tick)
        self._frame = 0
        rnd = random.Random(7)
        # x, y в долях экрана, z — глубина (0 — далеко, 1 — близко), скорость
        self.parts = [[rnd.random(), rnd.random(), rnd.random() ** 1.6, rnd.uniform(-1, 1), rnd.uniform(-1, 1)]
                      for _ in range(self.N)]
        self.mouse = QPointF(-1000, -1000)
        self.smooth = QPointF(-1000, -1000)

    def _tick(self, t):
        self._frame += 1
        if self._frame % 2 == 0 and self.isVisible() and get_setting("fx_background", True):
            dt = t - self.t if self.t else 0.066
            self.t = t
            from PySide6.QtGui import QCursor
            pos = self.mapFromGlobal(QCursor.pos())
            self.mouse = QPointF(pos) if self.rect().contains(pos) else QPointF(-1000, -1000)
            k = 0.18
            if self.smooth.x() < -500:
                self.smooth = QPointF(self.mouse)
            else:
                self.smooth = QPointF(self.smooth.x() + (self.mouse.x() - self.smooth.x()) * k,
                                      self.smooth.y() + (self.mouse.y() - self.smooth.y()) * k)
            for pt in self.parts:
                sp = 0.004 + 0.01 * pt[2]
                pt[0] = (pt[0] + pt[3] * sp * dt) % 1.0
                pt[1] = (pt[1] + pt[4] * sp * dt * 0.7) % 1.0
            self.update()

    def paintEvent(self, e):
        from .theme import palette
        pal = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        d = pal["dark"]
        p.fillRect(self.rect(), QColor(pal["base"]))
        for i, (col, x, y, rad) in enumerate(zip(pal["blobs"], (0.18, 0.82, 0.65, 0.15), (0.15, 0.25, 0.85, 0.85),
                                                 (0.55, 0.45, 0.5, 0.35))):
            cx = W * (x + 0.06 * math.sin(self.t * 0.21 + i * 1.7))
            cy = H * (y + 0.05 * math.cos(self.t * 0.17 + i * 2.3))
            r = max(W, H) * rad
            g = QRadialGradient(QPointF(cx, cy), r)
            c = QColor(col)
            c.setAlpha(70 if d else 55)
            g.setColorAt(0, c)
            c2 = QColor(col)
            c2.setAlpha(0)
            g.setColorAt(1, c2)
            p.fillRect(self.rect(), QBrush(g))
        # сетка, как у сайтов-лендингов
        p.setPen(QPen(QColor(255, 255, 255, 9) if d else QColor(30, 40, 90, 11), 1))
        step = 48
        for x in range(0, W, step):
            p.drawLine(x, 0, x, H)
        for y in range(0, H, step):
            p.drawLine(0, y, W, y)
        if not get_setting("fx_background", True):
            return
        m = self.smooth
        has_mouse = m.x() > -500
        # пятно света за курсором
        if has_mouse:
            from .theme import accent
            g = QRadialGradient(m, 260)
            a = QColor(accent())
            a.setAlpha(60 if d else 45)
            g.setColorAt(0, a)
            a2 = QColor(a)
            a2.setAlpha(0)
            g.setColorAt(1, a2)
            p.fillRect(QRectF(m.x() - 260, m.y() - 260, 520, 520), QBrush(g))
        # частицы с глубиной: ближние крупнее, ярче и сильнее смещаются за мышкой (параллакс)
        cx0, cy0 = (m.x() - W / 2, m.y() - H / 2) if has_mouse else (0.0, 0.0)
        pts = []
        for x, y, z, _, _ in self.parts:
            px = x * W - cx0 * 0.04 * z
            py = y * H - cy0 * 0.04 * z
            if has_mouse:           # расступаются от курсора
                dx, dy = px - m.x(), py - m.y()
                dd = math.hypot(dx, dy)
                if dd < 140 and dd > 0.1:
                    push = (140 - dd) / 140 * 28 * (0.4 + z)
                    px += dx / dd * push
                    py += dy / dd * push
            pts.append((px, py, z))
        base = QColor(255, 255, 255) if d else QColor(60, 70, 140)
        for i in range(len(pts)):
            x1, y1, z1 = pts[i]
            for j in range(i + 1, len(pts)):
                x2, y2, z2 = pts[j]
                dd = abs(x1 - x2) + abs(y1 - y2)
                if dd < 150:
                    c = QColor(base)
                    c.setAlpha(int((1 - dd / 150) * 38 * (0.3 + (z1 + z2) / 2)))
                    p.setPen(QPen(c, 1))
                    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
            if has_mouse:
                dd = math.hypot(x1 - m.x(), y1 - m.y())
                if dd < 220:
                    from .theme import accent
                    c = QColor(accent())
                    c.setAlpha(int((1 - dd / 220) * 120))
                    p.setPen(QPen(c, 1.2))
                    p.drawLine(QPointF(x1, y1), m)
        p.setPen(Qt.NoPen)
        for x, y, z in pts:
            c = QColor(base)
            c.setAlpha(int(60 + 150 * z) if d else int(50 + 110 * z))
            p.setBrush(c)
            r = 1.0 + 2.6 * z
            p.drawEllipse(QPointF(x, y), r, r)


# ============================================================== рисование анимаций

def _page(p: QPainter, r: QRectF, fill: QColor, fold: bool = True, lines: int = 4, line_col: QColor | None = None):
    path = QPainterPath()
    f = r.width() * 0.25
    path.moveTo(r.left(), r.top())
    path.lineTo(r.right() - (f if fold else 0), r.top())
    path.lineTo(r.right(), r.top() + (f if fold else 0))
    path.lineTo(r.right(), r.bottom())
    path.lineTo(r.left(), r.bottom())
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawPath(path)
    if fold:
        fp = QPainterPath()
        fp.moveTo(r.right() - f, r.top())
        fp.lineTo(r.right() - f, r.top() + f)
        fp.lineTo(r.right(), r.top() + f)
        fp.closeSubpath()
        p.setBrush(fill.darker(130))
        p.drawPath(fp)
    lc = line_col or QColor(255, 255, 255, 170)
    p.setBrush(lc)
    for i in range(lines):
        y = r.top() + r.height() * (0.35 + i * 0.14)
        w = r.width() * (0.62 if i % 3 == 2 else 0.74)
        p.drawRoundedRect(QRectF(r.left() + r.width() * 0.13, y, w, r.height() * 0.055), 2, 2)


def _badge(p: QPainter, c: QPointF, text: str, col: QColor, size: float = 13):
    f = QFont("Segoe UI", 1)
    f.setPixelSize(int(size))
    f.setBold(True)
    p.setFont(f)
    w = max(size * 2.2, len(text) * size * 0.68 + 10)
    rr = QRectF(c.x() - w / 2, c.y() - size * 0.75, w, size * 1.5)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawRoundedRect(rr, size * 0.4, size * 0.4)
    p.setPen(QColor("white"))
    p.drawText(rr, Qt.AlignCenter, text)


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _cycle(t: float, period: float) -> float:
    return (t % period) / period


def _arrow(p: QPainter, a: QPointF, b: QPointF, col: QColor, w: float = 3):
    p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(a, b)
    ang = math.atan2(b.y() - a.y(), b.x() - a.x())
    for s in (-1, 1):
        q = QPointF(b.x() - 8 * math.cos(ang + s * 0.5), b.y() - 8 * math.sin(ang + s * 0.5))
        p.drawLine(b, q)


BLUE, RED, GREEN, ORANGE, VIOLET, TEAL, GRAY = (QColor("#4f7cff"), QColor("#ef4444"), QColor("#22c55e"),
                                                  QColor("#f59e0b"), QColor("#8b5cf6"), QColor("#14b8a6"),
                                                  QColor("#94a3b8"))


def _conv(p, r, t, a_col, a_txt, b_col, b_txt):
    k = _ease((math.sin(t * 1.6) + 1) / 2)
    cx, cy = r.center().x(), r.center().y()
    pw, ph = r.height() * 0.5, r.height() * 0.66
    left = QRectF(cx - pw * 1.35, cy - ph / 2, pw, ph)
    right = QRectF(cx + pw * 0.35, cy - ph / 2, pw, ph)
    p.setOpacity(1 - 0.55 * k)
    _page(p, left, a_col)
    _badge(p, QPointF(left.center().x(), left.bottom() - 6), a_txt, a_col.darker(140), 11)
    p.setOpacity(0.45 + 0.55 * k)
    _page(p, right, b_col)
    _badge(p, QPointF(right.center().x(), right.bottom() - 6), b_txt, b_col.darker(140), 11)
    p.setOpacity(1)
    x = cx - pw * 0.3 + pw * 0.4 * k
    _arrow(p, QPointF(cx - pw * 0.3, cy), QPointF(max(x, cx - pw * 0.25) + 6, cy), QColor(255, 255, 255, 220))
    # бегущие точки-«данные»
    for i in range(3):
        u = _cycle(t + i * 0.33, 1.0)
        px = left.right() + (right.left() - left.right()) * u
        p.setBrush(QColor(255, 255, 255, int(200 * (1 - abs(u - 0.5) * 2))))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(px, cy - 12), 2.5, 2.5)


def anim_doc2pdf(p, r, t):
    _conv(p, r, t, BLUE, "DOC", RED, "PDF")


def anim_pdf2doc(p, r, t):
    _conv(p, r, t, RED, "PDF", BLUE, "DOC")


def anim_txt2doc(p, r, t):
    _conv(p, r, t, GRAY, "TXT", BLUE, "DOC")


def anim_csv(p, r, t):
    _conv(p, r, t, GREEN, "XLS", TEAL, "CSV")


def anim_pdf2xls(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    pw, ph = r.height() * 0.5, r.height() * 0.66
    left = QRectF(cx - pw * 1.35, cy - ph / 2, pw, ph)
    _page(p, left, RED)
    g = QRectF(cx + pw * 0.2, cy - ph / 2, pw * 1.15, ph)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawRoundedRect(g, 4, 4)
    rows, cols = 5, 3
    n = int((t * 6) % (rows * cols + 6))
    for i in range(rows):
        for j in range(cols):
            k = i * cols + j
            cell = QRectF(g.left() + 4 + j * (g.width() - 8) / cols, g.top() + 4 + i * (g.height() - 8) / rows,
                          (g.width() - 8) / cols - 2, (g.height() - 8) / rows - 2)
            p.setBrush(GREEN if (k < n and i == 0) else (QColor("#bbf7d0") if k < n else QColor("#e5e7eb")))
            p.drawRect(cell)
    _arrow(p, QPointF(left.right() + 4, cy), QPointF(g.left() - 4, cy), QColor(255, 255, 255, 220))


def anim_img2pdf(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    page = QRectF(cx + 6, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, RED, lines=0)
    _badge(p, QPointF(page.center().x(), page.bottom() - 7), "PDF", RED.darker(140), 11)
    cols = [ORANGE, TEAL, VIOLET]
    for i, c in enumerate(cols):
        u = _ease(_cycle(t * 0.6 + i / 3, 1.0) * 1.4)
        x = (cx - ph * 0.95) + (page.left() + 6 - (cx - ph * 0.95)) * u
        y = cy - ph * 0.28 + i * 8 - 12 * math.sin(u * math.pi)
        rr = QRectF(x, y, ph * 0.45, ph * 0.34)
        p.setOpacity(1 - max(0.0, u - 0.85) * 6)
        p.setBrush(QColor("white"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(rr, 3, 3)
        inner = rr.adjusted(3, 3, -3, -3)
        p.setBrush(c)
        p.drawRect(inner)
        p.setBrush(QColor(255, 255, 255, 180))
        tri = QPainterPath()
        tri.moveTo(inner.left(), inner.bottom())
        tri.lineTo(inner.left() + inner.width() * 0.45, inner.top() + inner.height() * 0.35)
        tri.lineTo(inner.right(), inner.bottom())
        p.drawPath(tri)
    p.setOpacity(1)


def anim_pdf2img(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    page = QRectF(cx - ph * 0.95, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, RED)
    for i, c in enumerate([ORANGE, TEAL, VIOLET]):
        u = _ease(_cycle(t * 0.6 + i / 3, 1.0) * 1.3)
        x = page.right() - 20 + u * ph * 0.9
        y = cy - ph * 0.2 + (i - 1) * 16 * u
        rr = QRectF(x, y, ph * 0.42, ph * 0.32)
        p.setOpacity(min(1, u * 3))
        p.setBrush(QColor("white"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(rr, 3, 3)
        p.setBrush(c)
        p.drawRect(rr.adjusted(3, 3, -3, -3))
    p.setOpacity(1)


def anim_formats(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    labels = [("DOC", BLUE), ("PDF", RED), ("XLS", GREEN), ("PPT", ORANGE), ("ODT", TEAL), ("RTF", VIOLET)]
    R = r.height() * 0.34
    for i, (txt, c) in enumerate(labels):
        a = t * 0.9 + i * 2 * math.pi / len(labels)
        x, y = cx + R * 1.5 * math.cos(a), cy + R * 0.55 * math.sin(a)
        depth = (math.sin(a) + 1) / 2
        p.setOpacity(0.35 + 0.65 * depth)
        _badge(p, QPointF(x, y), txt, c, 11 + 5 * depth)
    p.setOpacity(1)


def anim_text(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    page = QRectF(cx - ph * 0.9, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, BLUE)
    for i in range(4):
        u = _cycle(t * 0.7 + i * 0.25, 1.0)
        x = page.right() + 4 + u * ph * 0.8
        y = page.top() + ph * (0.3 + i * 0.15)
        p.setOpacity(1 - u)
        p.setBrush(QColor(255, 255, 255, 220))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(x, y, ph * 0.4, 4), 2, 2)
    p.setOpacity(1)
    _badge(p, QPointF(cx + ph * 0.55, page.bottom() - 4), "TXT", GRAY.darker(130), 11)


def anim_merge(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.6
    k = _ease((math.sin(t * 1.5) + 1) / 2)
    off = ph * 0.55 * (1 - k)
    for i, (c, s) in enumerate(((ORANGE, -1), (RED, 1))):
        rr = QRectF(cx - ph * 0.36 + s * off + i * 6, cy - ph / 2 + i * 6, ph * 0.72, ph)
        _page(p, rr, c)
    if k > 0.9:
        p.setPen(QPen(QColor("white"), 2))
        p.drawText(QRectF(cx - 30, r.bottom() - 18, 60, 16), Qt.AlignCenter, "1 файл")


def anim_split(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    k = _ease(_cycle(t * 0.6, 1.0) * 1.6)
    gap = 14 * k
    page = QRectF(cx - ph * 0.36, cy - ph / 2, ph * 0.72, ph)
    p.save()
    p.setClipRect(QRectF(page.left() - 30, page.top() - 30, page.width() + 60, page.height() / 2 + 30))
    p.translate(0, -gap)
    _page(p, page, RED)
    p.restore()
    p.save()
    p.setClipRect(QRectF(page.left() - 30, cy, page.width() + 60, page.height()))
    p.translate(0, gap)
    _page(p, page, RED)
    p.restore()
    sx = page.left() - 16 + (page.width() + 32) * min(1, k * 1.2)
    p.setPen(QPen(QColor("white"), 2, Qt.DashLine))
    p.drawLine(QPointF(page.left() - 10, cy), QPointF(sx, cy))
    f = QFont("Segoe UI Emoji")
    f.setPixelSize(20)
    p.setFont(f)
    p.drawText(QPointF(sx - 6, cy + 8), "✂")


def anim_rotate(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.6
    step = int(t / 1.6) % 4
    frac = _ease(min(1, (t % 1.6) / 0.6))
    ang = (step + frac) * 90
    p.save()
    p.translate(cx, cy)
    p.rotate(ang)
    _page(p, QRectF(-ph * 0.36, -ph / 2, ph * 0.72, ph), RED)
    p.restore()
    p.setPen(QPen(QColor(255, 255, 255, 200), 2.5, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    rr = QRectF(cx - ph * 0.75, cy - ph * 0.75, ph * 1.5, ph * 1.5)
    p.drawArc(rr, int((ang + 30) * 16), 100 * 16)


def anim_pages(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.5
    order = [0, 1, 2]
    phase = int(t / 1.4) % 3
    order = order[phase:] + order[:phase]
    k = _ease((t % 1.4) / 0.7)
    cols = [RED, ORANGE, VIOLET]
    for pos, idx in enumerate(order):
        x = cx - ph * 1.25 + pos * ph * 0.85
        if pos == 0:
            x = cx - ph * 1.25 + (1 - k) * ph * 1.7
        rr = QRectF(x, cy - ph / 2 - (8 if pos == 0 else 0) * (1 - k), ph * 0.72, ph)
        _page(p, rr, cols[idx], lines=2)
        _badge(p, QPointF(rr.center().x(), rr.top() + 14), str(idx + 1), cols[idx].darker(150), 11)


def anim_compress(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    k = (math.sin(t * 2.2) + 1) / 2
    w = ph * 0.72 * (1 - 0.35 * k)
    h = ph * (1 - 0.2 * k)
    _page(p, QRectF(cx - w / 2, cy - h / 2, w, h), RED)
    for s in (-1, 1):
        x0 = cx + s * (ph * 0.85)
        x1 = cx + s * (w / 2 + 8)
        _arrow(p, QPointF(x0, cy), QPointF(x1, cy), QColor(255, 255, 255, 210))
    mb = 10 - 7 * k
    _badge(p, QPointF(cx, r.bottom() - 10), f"{mb:.1f} МБ", GREEN.darker(120), 11)


def anim_lock(p, r, t, unlock=False):
    cx, cy = r.center().x(), r.center().y() + 8
    s = r.height() * 0.34
    k = _ease((math.sin(t * 1.8) + 1) / 2)
    lift = (k if unlock else 1 - k) * s * 0.35
    p.setPen(QPen(QColor("#e2e8f0"), s * 0.16, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(cx - s * 0.45, cy - s * 0.2 - lift * (0 if unlock else 1))
    path.lineTo(cx - s * 0.45, cy - s * 0.55 - lift)
    path.arcTo(QRectF(cx - s * 0.45, cy - s * 1.0 - lift, s * 0.9, s * 0.9), 180, -180)
    path.lineTo(cx + s * 0.45, cy - s * 0.2 - lift)
    p.drawPath(path)
    body = QRectF(cx - s * 0.7, cy - s * 0.25, s * 1.4, s * 1.05)
    g = QLinearGradient(body.topLeft(), body.bottomRight())
    g.setColorAt(0, QColor("#fbbf24"))
    g.setColorAt(1, QColor("#f59e0b"))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(body, 6, 6)
    p.setBrush(QColor("#7c2d12"))
    p.drawEllipse(QPointF(cx, cy + s * 0.2), s * 0.12, s * 0.12)
    stars = "✱✱✱✱" if not unlock else ""
    if stars:
        p.setPen(QColor(255, 255, 255, int(255 * (1 - k))))
        f = QFont("Segoe UI")
        f.setPixelSize(12)
        p.setFont(f)
        p.drawText(QRectF(cx - 40, body.bottom() + 2, 80, 16), Qt.AlignCenter, "••••")


def anim_unlock(p, r, t):
    anim_lock(p, r, t, unlock=True)


def anim_watermark(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    page = QRectF(cx - ph * 0.36, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, QColor("#f8fafc"), line_col=QColor("#cbd5e1"))
    k = (math.sin(t * 1.5) + 1) / 2
    p.save()
    p.translate(page.center())
    p.rotate(-45)
    f = QFont("Segoe UI")
    f.setPixelSize(int(ph * 0.17))
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(239, 68, 68, int(60 + 150 * k)))
    p.drawText(QRectF(-ph, -ph * 0.15, ph * 2, ph * 0.3), Qt.AlignCenter, "ОБРАЗЕЦ")
    p.restore()


def anim_numbers(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.6
    n = int(t * 1.3) % 9 + 1
    for i in range(3):
        rr = QRectF(cx - ph * 0.95 + i * ph * 0.62, cy - ph / 2, ph * 0.56, ph * 0.78)
        _page(p, rr, RED if i == 1 else RED.darker(130), lines=2)
        _badge(p, QPointF(rr.center().x(), rr.bottom() - 2), str(max(1, n - 1 + i)), QColor("#111827"), 11)


def anim_extractimg(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    page = QRectF(cx - ph * 0.6, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, RED, lines=1)
    u = _ease(_cycle(t * 0.6, 1.0) * 1.4)
    rr = QRectF(page.left() + ph * 0.12 + u * ph * 0.6, page.top() + ph * 0.4 - u * ph * 0.15, ph * 0.5, ph * 0.38)
    p.setBrush(QColor("white"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(rr, 3, 3)
    p.setBrush(ORANGE)
    p.drawRect(rr.adjusted(3, 3, -3, -3))
    p.setBrush(QColor("#fde68a"))
    p.drawEllipse(QPointF(rr.right() - 10, rr.top() + 10), 4, 4)


def anim_info(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    page = QRectF(cx - ph * 0.36, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, RED)
    a = t * 1.6
    mx, my = cx + math.cos(a) * ph * 0.25, cy + math.sin(a * 1.3) * ph * 0.25
    p.setPen(QPen(QColor("white"), 4, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(QColor(255, 255, 255, 60))
    p.drawEllipse(QPointF(mx, my), ph * 0.18, ph * 0.18)
    p.drawLine(QPointF(mx + ph * 0.13, my + ph * 0.13), QPointF(mx + ph * 0.3, my + ph * 0.3))


def anim_ai(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    for i in range(7):
        a = t * 0.8 + i * 0.9
        rad = r.height() * (0.18 + 0.14 * ((i * 37) % 5) / 5)
        x, y = cx + math.cos(a) * rad * 1.6, cy + math.sin(a * 1.2) * rad
        s = 5 + 4 * (math.sin(t * 3 + i) + 1) / 2
        _star(p, QPointF(x, y), s, QColor.fromHsv(int((t * 40 + i * 50) % 360), 160, 255))
    _star(p, QPointF(cx, cy), 16 + 3 * math.sin(t * 2.5), QColor("#fef08a"))


def _star(p, c, s, col):
    path = QPainterPath()
    for i in range(8):
        a = i * math.pi / 4
        rr = s if i % 2 == 0 else s * 0.35
        pt = QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPath(path)


def anim_chat(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    n = int(t * 0.9) % 4
    for i in range(min(n + 1, 3)):
        right = i % 2 == 1
        w, h = r.height() * 0.85, r.height() * 0.2
        x = cx + (0 if right else -w) * 0.95 + (6 if right else -6)
        y = cy - r.height() * 0.32 + i * h * 1.25
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE if right else QColor("#334155"))
        p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
        if i == min(n, 2):
            for d in range(3):
                p.setBrush(QColor(255, 255, 255, 120 + int(135 * ((math.sin(t * 6 - d) + 1) / 2))))
                p.drawEllipse(QPointF(x + w * 0.3 + d * 10, y + h / 2), 2.5, 2.5)


def anim_write(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.72
    page = QRectF(cx - ph * 0.5, cy - ph / 2, ph, ph)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f8fafc"))
    p.drawRoundedRect(page, 5, 5)
    total = (t * 0.45) % 1.15
    for i in range(5):
        frac = max(0.0, min(1.0, total * 5 - i))
        w = (page.width() - 24) * (0.9 if i % 2 == 0 else 0.7) * frac
        y = page.top() + 14 + i * 13
        p.setBrush(BLUE if i == 0 else QColor("#94a3b8"))
        p.drawRoundedRect(QRectF(page.left() + 12, y, w, 6 if i else 8), 2, 2)
        if 0 < frac < 1:
            if int(t * 4) % 2:
                p.setBrush(QColor("#111827"))
                p.drawRect(QRectF(page.left() + 13 + w, y - 2, 2, 11))


def anim_sheet(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.05, r.height() * 0.72
    g = QRectF(cx - W / 2, cy - H / 2, W, H)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f8fafc"))
    p.drawRoundedRect(g, 5, 5)
    p.setPen(QPen(QColor("#d1d5db"), 1))
    for i in range(1, 5):
        p.drawLine(QPointF(g.left(), g.top() + i * H / 5), QPointF(g.right(), g.top() + i * H / 5))
    p.setPen(Qt.NoPen)
    for i in range(5):
        h = H * (0.2 + 0.6 * (math.sin(t * 1.4 + i * 0.9) + 1) / 2)
        p.setBrush(GREEN if i % 2 else QColor("#16a34a"))
        p.drawRoundedRect(QRectF(g.left() + 10 + i * (W - 20) / 5, g.bottom() - h, (W - 20) / 5 - 6, h - 4), 2, 2)
    _badge(p, QPointF(g.right() - 14, g.top() + 10), "Σ", QColor("#166534"), 11)


def anim_slides(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.0, r.height() * 0.56
    cols = [ORANGE, VIOLET, BLUE]
    i = int(t / 1.5) % 3
    k = _ease((t % 1.5) / 0.6)
    back = QRectF(cx - W / 2 + 8, cy - H / 2 + 8, W, H)
    p.setPen(Qt.NoPen)
    p.setBrush(cols[(i + 1) % 3].darker(130))
    p.drawRoundedRect(back, 5, 5)
    p.save()
    p.translate(cx, cy)
    tr = QTransform()
    tr.rotate(-90 * (1 - k) if k < 1 else 0, Qt.YAxis)
    p.setTransform(tr, True)
    front = QRectF(-W / 2, -H / 2, W, H)
    p.setBrush(cols[i])
    p.drawRoundedRect(front, 5, 5)
    p.setBrush(QColor(255, 255, 255, 220))
    p.drawRoundedRect(QRectF(front.left() + 10, front.top() + 10, W * 0.55, 8), 3, 3)
    for j in range(3):
        p.drawRoundedRect(QRectF(front.left() + 14, front.top() + 28 + j * 10, W * 0.4, 5), 2, 2)
    p.restore()


def anim_form(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.72
    page = QRectF(cx - ph * 0.42, cy - ph / 2, ph * 0.84, ph)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f8fafc"))
    p.drawRoundedRect(page, 5, 5)
    n = (t * 0.8) % 5
    for i in range(4):
        y = page.top() + 12 + i * ph * 0.22
        p.setBrush(QColor("#cbd5e1"))
        p.drawRoundedRect(QRectF(page.left() + 8, y, ph * 0.18, 6), 2, 2)
        box = QRectF(page.left() + ph * 0.28, y - 3, page.width() - ph * 0.35, 12)
        p.setBrush(QColor("#e2e8f0"))
        p.drawRoundedRect(box, 3, 3)
        frac = max(0.0, min(1.0, n - i))
        p.setBrush(VIOLET)
        p.drawRoundedRect(QRectF(box.left() + 2, box.top() + 3, (box.width() - 4) * frac, 6), 2, 2)


def anim_idcard(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.0, r.height() * 0.62
    k = math.sin(t * 1.2) * 18
    p.save()
    p.translate(cx, cy)
    tr = QTransform()
    tr.rotate(k, Qt.YAxis)
    p.setTransform(tr, True)
    card = QRectF(-W / 2, -H / 2, W, H)
    g = QLinearGradient(card.topLeft(), card.bottomRight())
    g.setColorAt(0, TEAL)
    g.setColorAt(1, QColor("#0e7490"))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(card, 7, 7)
    p.setBrush(QColor(255, 255, 255, 230))
    p.drawEllipse(QPointF(card.left() + H * 0.33, 0), H * 0.22, H * 0.22)
    for j in range(3):
        p.drawRoundedRect(QRectF(card.left() + H * 0.65, -H * 0.25 + j * H * 0.2, W * 0.45 - j * 10, 6), 2, 2)
    p.restore()


def anim_mail(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 0.62, r.height() * 0.4
    for i in range(4):
        u = _ease(_cycle(t * 0.5 + i * 0.25, 1.0) * 1.3)
        ang = (i - 1.5) * 18 * u
        p.save()
        p.translate(cx, cy + 10)
        p.rotate(ang)
        p.translate(0, -u * 14)
        env = QRectF(-W / 2, -H / 2, W, H)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f8fafc"))
        p.drawRoundedRect(env, 3, 3)
        p.setPen(QPen(VIOLET, 2))
        p.drawLine(env.topLeft(), QPointF(0, 0))
        p.drawLine(env.topRight(), QPointF(0, 0))
        p.restore()


def anim_film(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.width() * 0.8, r.height() * 0.5
    strip = QRectF(cx - W / 2, cy - H / 2, W, H)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#111827"))
    p.drawRect(strip)
    off = (t * 30) % 24
    p.setBrush(QColor("#f8fafc"))
    x = strip.left() - 24 + off
    while x < strip.right():
        p.drawRect(QRectF(x, strip.top() + 3, 10, 5))
        p.drawRect(QRectF(x, strip.bottom() - 8, 10, 5))
        x += 24
    cols = [ORANGE, VIOLET, BLUE, TEAL]
    fw = H * 0.95
    off2 = (t * 30) % (fw + 8)
    x = strip.left() - fw + off2
    i = 0
    while x < strip.right():
        rr = QRectF(x, strip.top() + 11, fw, H - 22).intersected(strip)
        p.setBrush(cols[i % 4])
        p.drawRect(rr)
        x += fw + 8
        i += 1


def anim_doc2slides(p, r, t):
    _conv(p, r, t, BLUE, "DOC", ORANGE, "PPT")


def anim_table2slides(p, r, t):
    _conv(p, r, t, GREEN, "XLS", ORANGE, "PPT")


def anim_soon(p, r, t, emoji="✨"):
    cx, cy = r.center().x(), r.center().y()
    f = QFont("Segoe UI Emoji")
    f.setPixelSize(int(r.height() * 0.42))
    p.setFont(f)
    p.setOpacity(0.75)
    p.drawText(QRectF(r.left(), cy - r.height() * 0.35 + 4 * math.sin(t * 1.5), r.width(), r.height() * 0.7),
               Qt.AlignCenter, emoji)
    p.setOpacity(1)
    # блик, пробегающий по плитке
    x = r.left() - 60 + ((t * 90) % (r.width() + 120))
    g = QLinearGradient(QPointF(x, 0), QPointF(x + 60, 0))
    g.setColorAt(0, QColor(255, 255, 255, 0))
    g.setColorAt(0.5, QColor(255, 255, 255, 40))
    g.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(r, g)


# ---------------------------------------------------------------- этап 3: скан, картинки, QR, подписи

def _photo(p, r: QRectF, sky=QColor("#60a5fa"), hill=QColor("#22c55e")):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 240))
    p.drawRoundedRect(r, 5, 5)
    inner = r.adjusted(5, 5, -5, -5)
    p.setBrush(sky)
    p.drawRect(inner)
    p.setBrush(QColor("#fde047"))
    p.drawEllipse(QPointF(inner.right() - inner.width() * 0.25, inner.top() + inner.height() * 0.28),
                  inner.height() * 0.12, inner.height() * 0.12)
    path = QPainterPath()
    path.moveTo(inner.left(), inner.bottom())
    path.lineTo(inner.left() + inner.width() * 0.35, inner.top() + inner.height() * 0.45)
    path.lineTo(inner.left() + inner.width() * 0.6, inner.bottom() - inner.height() * 0.25)
    path.lineTo(inner.left() + inner.width() * 0.78, inner.top() + inner.height() * 0.6)
    path.lineTo(inner.right(), inner.bottom())
    path.closeSubpath()
    p.setBrush(hill)
    p.drawPath(path)


def anim_ocr(p, r, t):
    """Скан: луч сканера идёт по странице, за ним появляются строки текста."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.7
    page = QRectF(cx - ph * 0.38, cy - ph / 2, ph * 0.76, ph)
    _page(p, page, QColor(255, 255, 255, 235), lines=0)
    u = _cycle(t, 2.2)
    y = page.top() + 10 + (page.height() - 20) * u
    for i in range(6):
        ly = page.top() + 14 + i * (page.height() - 24) / 6
        w = page.width() * (0.75 if i % 3 else 0.5)
        p.setPen(QPen(QColor(30, 41, 59, 200 if ly < y else 40), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(page.left() + 9, ly), QPointF(page.left() + 9 + w * (1 if ly < y else 0.6), ly))
    g = QLinearGradient(0, y - 14, 0, y + 2)
    g.setColorAt(0, QColor(56, 189, 248, 0))
    g.setColorAt(1, QColor(56, 189, 248, 170))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRect(QRectF(page.left() - 6, y - 14, page.width() + 12, 16))
    p.setPen(QPen(QColor("#38bdf8"), 2))
    p.drawLine(QPointF(page.left() - 8, y), QPointF(page.right() + 8, y))
    _badge(p, QPointF(page.right() + 4, page.bottom() - 6), "Aa", BLUE.darker(130), 11)


def anim_imgconvert(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    _photo(p, QRectF(cx - s * 0.6, cy - s * 0.45, s * 1.2, s * 0.9))
    names = ["JPG", "PNG", "WEBP", "HEIC", "ICO"]
    k = int(t / 0.9) % len(names)
    u = (t % 0.9) / 0.9
    p.setOpacity(min(1, u * 4) * (1 - max(0, u - 0.8) * 5))
    _badge(p, QPointF(cx + s * 0.55, cy + s * 0.45), names[k], VIOLET.darker(120), 12)
    p.setOpacity(1)


def anim_imgcompress(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    k = 0.55 + 0.45 * (math.sin(t * 2) + 1) / 2
    s = r.height() * 0.6 * k
    _photo(p, QRectF(cx - s * 0.6, cy - s * 0.42, s * 1.2, s * 0.84))
    p.setPen(QPen(QColor(255, 255, 255, 200), 2.5, Qt.SolidLine, Qt.RoundCap))
    for sx in (-1, 1):
        x0 = cx + sx * r.height() * 0.55
        x1 = cx + sx * (s * 0.6 + 8)
        _arrow(p, QPointF(x0, cy), QPointF(x1, cy), QColor(255, 255, 255, 200), 2.5)


def anim_imgresize(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    k = 0.6 + 0.4 * (math.sin(t * 1.7) + 1) / 2
    w, h = r.height() * 0.85 * k, r.height() * 0.6 * k
    rr = QRectF(cx - w / 2, cy - h / 2, w, h)
    _photo(p, rr)
    p.setPen(QPen(QColor(255, 255, 255, 230), 2, Qt.DashLine))
    p.setBrush(Qt.NoBrush)
    p.drawRect(rr.adjusted(-4, -4, 4, 4))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    for pt in (rr.topLeft(), rr.topRight(), rr.bottomLeft(), rr.bottomRight()):
        p.drawRect(QRectF(pt.x() - 4, pt.y() - 4, 8, 8))


def anim_imgcrop(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    w, h = r.height() * 0.95, r.height() * 0.66
    full = QRectF(cx - w / 2, cy - h / 2, w, h)
    _photo(p, full)
    k = _ease((math.sin(t * 1.4) + 1) / 2)
    crop = full.adjusted(w * 0.18 * k, h * 0.14 * k, -w * 0.18 * k, -h * 0.14 * k)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 120))
    for part in (QRectF(full.left(), full.top(), full.width(), crop.top() - full.top()),
                 QRectF(full.left(), crop.bottom(), full.width(), full.bottom() - crop.bottom()),
                 QRectF(full.left(), crop.top(), crop.left() - full.left(), crop.height()),
                 QRectF(crop.right(), crop.top(), full.right() - crop.right(), crop.height())):
        p.drawRect(part)
    p.setPen(QPen(QColor("white"), 2.5))
    p.setBrush(Qt.NoBrush)
    p.drawRect(crop)


def anim_imgrotate(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.55
    step = int(t / 1.5) % 4
    frac = _ease(min(1, (t % 1.5) / 0.5))
    p.save()
    p.translate(cx, cy)
    p.rotate((step + frac) * 90)
    _photo(p, QRectF(-s * 0.6, -s * 0.42, s * 1.2, s * 0.84))
    p.restore()


def anim_bgremove(p, r, t):
    """Удаление фона: шахматка «прозрачности» проступает вокруг предмета."""
    cx, cy = r.center().x(), r.center().y()
    w, h = r.height() * 0.95, r.height() * 0.7
    full = QRectF(cx - w / 2, cy - h / 2, w, h)
    u = _ease((math.sin(t * 1.3) + 1) / 2)
    cell = 9
    p.setPen(Qt.NoPen)
    for i in range(int(w / cell) + 1):
        for j in range(int(h / cell) + 1):
            p.setBrush(QColor(255, 255, 255, 230) if (i + j) % 2 else QColor(200, 205, 215, 230))
            p.drawRect(QRectF(full.left() + i * cell, full.top() + j * cell,
                              min(cell, full.right() - full.left() - i * cell), min(cell, full.bottom() - full.top() - j * cell)))
    p.setOpacity(1 - u)
    p.setBrush(QColor("#22c55e"))
    p.drawRect(full)
    p.setOpacity(1)
    p.setBrush(QColor("#ef4444"))
    p.drawEllipse(full.center(), h * 0.3, h * 0.3)
    p.setBrush(QColor(255, 255, 255, 120))
    p.drawEllipse(QPointF(full.center().x() - h * 0.1, full.center().y() - h * 0.1), h * 0.08, h * 0.08)


def _qr(p, rr: QRectF, seed: int = 7, alpha: int = 255):
    n = 11
    c = rr.width() / n
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, alpha))
    p.drawRoundedRect(rr.adjusted(-4, -4, 4, 4), 4, 4)
    dark = QColor(15, 23, 42, alpha)
    for i in range(n):
        for j in range(n):
            finder = any(i in a and j in b for a, b in ((range(0, 3), range(0, 3)), (range(8, 11), range(0, 3)),
                                                          (range(0, 3), range(8, 11))))
            on = finder or ((i * 7 + j * 13 + seed) * 2654435761 >> 7) % 3 == 0
            if on:
                p.setBrush(dark)
                p.drawRect(QRectF(rr.left() + i * c, rr.top() + j * c, c + 0.4, c + 0.4))


def anim_qrmake(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.62
    rr = QRectF(cx - s / 2, cy - s / 2, s, s)
    k = _cycle(t, 2.4)
    _qr(p, rr, int(t / 2.4))
    # клетки «набираются» сверху вниз
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawRect(QRectF(rr.left() - 1, rr.top() + s * min(1, k * 1.4), s + 2, s * (1 - min(1, k * 1.4)) + 1))


def anim_qrread(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    rr = QRectF(cx - s / 2, cy - s / 2, s, s)
    _qr(p, rr, 3)
    u = _cycle(t, 1.6)
    y = rr.top() + s * u
    p.setPen(QPen(QColor("#ef4444"), 2.5))
    p.drawLine(QPointF(rr.left() - 10, y), QPointF(rr.right() + 10, y))
    p.setPen(QPen(QColor("white"), 3, Qt.SolidLine, Qt.RoundCap))
    d, m = s * 0.75, 10
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        x, yy = cx + sx * d, cy + sy * d
        p.drawLine(QPointF(x, yy), QPointF(x - sx * m, yy))
        p.drawLine(QPointF(x, yy), QPointF(x, yy - sy * m))


def anim_labels(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    cw, ch = r.height() * 0.42, r.height() * 0.24
    for i in range(3):
        for j in range(2):
            k = (i + j * 3)
            vis = (t * 3) % 8 > k
            x = cx - cw * 1.5 - 4 + i * (cw + 4)
            y = cy - ch - 2 + j * (ch + 4)
            p.setOpacity(1 if vis else 0.25)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawRoundedRect(QRectF(x, y, cw, ch), 3, 3)
            p.setBrush(QColor(15, 23, 42))
            for b in range(9):
                bw = 1.5 if b % 3 else 2.5
                p.drawRect(QRectF(x + 6 + b * (cw - 12) / 9, y + 4, bw, ch - 10))
    p.setOpacity(1)


def anim_stamp(p, r, t):
    """Печать опускается на лист и оставляет синий оттиск."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.72
    page = QRectF(cx - ph * 0.38, cy - ph / 2, ph * 0.76, ph)
    _page(p, page, QColor(255, 255, 255, 235), lines=4, line_col=QColor(30, 41, 59, 80))
    u = _cycle(t, 2.0)
    hit = 0.45
    sc = QPointF(page.center().x() + ph * 0.08, page.bottom() - ph * 0.22)
    rad = ph * 0.17
    if u > hit:
        a = int(230 * min(1, (u - hit) * 6))
        p.setPen(QPen(QColor(37, 70, 200, a), 2.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(sc, rad, rad)
        p.drawEllipse(sc, rad * 0.7, rad * 0.7)
    lift = max(0.0, (hit - u) / hit) if u < hit else min(1.0, (u - hit) * 2.2)
    top = sc.y() - rad - 6 - lift * ph * 0.45
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#7c3aed"))
    p.drawRoundedRect(QRectF(sc.x() - rad * 0.95, top, rad * 1.9, rad * 0.55), 4, 4)
    p.setBrush(QColor("#a78bfa"))
    p.drawRoundedRect(QRectF(sc.x() - rad * 0.3, top - rad * 0.9, rad * 0.6, rad * 0.95), 4, 4)


def anim_signword(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.72
    page = QRectF(cx - ph * 0.38, cy - ph / 2, ph * 0.76, ph)
    _page(p, page, BLUE)
    u = _cycle(t, 2.2)
    path = QPainterPath()
    x0, y0 = page.left() + 10, page.bottom() - ph * 0.2
    path.moveTo(x0, y0)
    n = 40
    for i in range(1, n):
        x = x0 + (page.width() - 20) * i / n
        y = y0 + math.sin(i * 0.55) * 6 - (i % 9 == 0) * 6
        path.lineTo(x, y)
    p.setPen(QPen(QColor("white"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.setClipRect(QRectF(page.left(), page.top(), 10 + (page.width() - 10) * min(1, u * 1.3), page.height()))
    p.drawPath(path)
    p.setClipping(False)


def anim_pdfedit(p, r, t):
    """Редактор PDF: карандаш подчёркивает строку, маркер подсвечивает, чёрная плашка скрывает."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.72
    page = QRectF(cx - ph * 0.38, cy - ph / 2, ph * 0.76, ph)
    _page(p, page, QColor(255, 255, 255, 235), lines=0)
    u = _cycle(t, 3.0)
    for i in range(5):
        ly = page.top() + 16 + i * (page.height() - 26) / 5
        p.setPen(QPen(QColor(30, 41, 59, 170), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(page.left() + 9, ly), QPointF(page.right() - 12, ly))
    y1 = page.top() + 16 + (page.height() - 26) / 5
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(253, 224, 71, 150))
    p.drawRect(QRectF(page.left() + 7, y1 - 5, (page.width() - 16) * min(1, u * 3), 10))
    if u > 0.4:
        y3 = page.top() + 16 + 3 * (page.height() - 26) / 5
        p.setBrush(QColor(0, 0, 0, 230))
        p.drawRect(QRectF(page.left() + 7, y3 - 5, (page.width() - 16) * min(1, (u - 0.4) * 3), 10))
    pen_x = page.left() + 9 + (page.width() - 20) * min(1, u * 3)
    p.setPen(QPen(QColor("#f472b6"), 5, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(pen_x, y1 - 2), QPointF(pen_x + 12, y1 - 18))



# ============================================================== этап 4: файлы, сравнение, данные, поиск, история

def _txt(p, rect: QRectF, text: str, size: float = 11, col=QColor("white"), bold=True, align=Qt.AlignCenter):
    f = QFont("Segoe UI", 1)
    f.setPixelSize(int(size))
    f.setBold(bold)
    p.setFont(f)
    p.setPen(col)
    p.drawText(rect, align, text)


def _folder(p, r: QRectF, col: QColor):
    p.setPen(Qt.NoPen)
    p.setBrush(col.darker(115))
    p.drawRoundedRect(QRectF(r.left(), r.top(), r.width() * 0.45, r.height() * 0.3), 3, 3)
    p.setBrush(col)
    p.drawRoundedRect(QRectF(r.left(), r.top() + r.height() * 0.15, r.width(), r.height() * 0.85), 4, 4)


def _grid(p, g: QRectF, rows: int, cols: int, bg=QColor("#f8fafc"), line=QColor("#cbd5e1")):
    p.setPen(Qt.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(g, 4, 4)
    p.setPen(QPen(line, 1))
    for i in range(1, rows):
        y = g.top() + i * g.height() / rows
        p.drawLine(QPointF(g.left(), y), QPointF(g.right(), y))
    for j in range(1, cols):
        x = g.left() + j * g.width() / cols
        p.drawLine(QPointF(x, g.top()), QPointF(x, g.bottom()))


def _cell(g: QRectF, rows: int, cols: int, r_: int, c_: int) -> QRectF:
    w, h = g.width() / cols, g.height() / rows
    return QRectF(g.left() + c_ * w + 1, g.top() + r_ * h + 1, w - 2, h - 2)


def anim_rename(p, r, t):
    """Имена файлов по очереди превращаются в «Отпуск_001, 002…»."""
    cx, cy = r.center().x(), r.center().y()
    W, h = r.height() * 1.25, r.height() * 0.17
    k = _cycle(t, 3.0)
    for i in range(3):
        y = cy - h * 1.8 + i * h * 1.3
        row = QRectF(cx - W / 2, y, W, h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 40))
        p.drawRoundedRect(row, 4, 4)
        p.setBrush(VIOLET)
        p.drawRoundedRect(QRectF(row.left() + 4, row.top() + 3, h - 6, h - 6), 2, 2)
        done = k > 0.2 + i * 0.22
        name = f"Отпуск_{i + 1:03d}.jpg" if done else ["IMG_4821.JPG", "photo (3).jpg", "Без имени.jpg"][i]
        _txt(p, QRectF(row.left() + h + 2, row.top(), W - h - 4, h), name, h * 0.62,
             QColor("#bbf7d0") if done else QColor(255, 255, 255, 220), bold=done, align=Qt.AlignVCenter | Qt.AlignLeft)


def anim_dupes(p, r, t):
    """Две одинаковые фотографии, одна отъезжает в «Дубли»."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.42
    k = _ease(_cycle(t, 2.6) * 1.5)
    _photo(p, QRectF(cx - s * 1.25, cy - s * 0.4, s, s * 0.8))
    p.save()
    p.setOpacity(1 - 0.6 * k)
    _photo(p, QRectF(cx - s * 0.2 + k * s * 0.55, cy - s * 0.4 + k * s * 0.35, s * (1 - 0.35 * k), s * 0.8 * (1 - 0.35 * k)))
    p.restore()
    _badge(p, QPointF(cx - s * 0.2 + s * 0.5, cy - s * 0.55), "=", RED, 12)
    _folder(p, QRectF(cx + s * 0.75, cy + s * 0.05, s * 0.6, s * 0.48), ORANGE)


def anim_sort(p, r, t):
    """Файлы разлетаются по цветным папкам."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.3
    cols = [BLUE, GREEN, RED]
    for i, c in enumerate(cols):
        _folder(p, QRectF(cx - s * 1.9 + i * s * 1.35, cy + s * 0.35, s * 1.05, s * 0.8), c)
    for i in range(3):
        u = _ease(_cycle(t + i * 0.45, 1.35))
        sx, sy = cx - s * 0.25, cy - s * 1.35
        tx, ty = cx - s * 1.9 + i * s * 1.35 + s * 0.3, cy + s * 0.5
        x, y = sx + (tx - sx) * u, sy + (ty - sy) * u - math.sin(u * math.pi) * s * 0.5
        p.setOpacity(1 - 0.7 * max(0, u - 0.7) / 0.3)
        _page(p, QRectF(x, y, s * 0.45, s * 0.6), cols[i].lighter(115), lines=0)
        p.setOpacity(1)


def anim_zip(p, r, t, unpack=False):
    """Листы влетают в коробку-архив (или вылетают из неё)."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.4
    box = QRectF(cx - s * 0.75, cy - s * 0.1, s * 1.5, s * 0.95)
    for i in range(3):
        u = _cycle(t + i * 0.5, 1.5)
        u = 1 - u if unpack else u
        x = cx - s * 1.6 + i * s * 1.1 + (cx - s * 0.2 - (cx - s * 1.6 + i * s * 1.1)) * _ease(u)
        y = cy - s * 1.2 + (s * 1.1) * _ease(u)
        p.setOpacity(1 - _ease(max(0, u - 0.75) / 0.25))
        _page(p, QRectF(x, y, s * 0.42, s * 0.55), [BLUE, GREEN, RED][i], lines=0)
    p.setOpacity(1)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#a16207"))
    p.drawRoundedRect(box, 5, 5)
    p.setBrush(QColor("#ca8a04"))
    p.drawRect(QRectF(box.left(), box.top(), box.width(), box.height() * 0.22))
    p.setBrush(QColor("#e5e7eb"))
    for k in range(5):
        p.drawRect(QRectF(cx - 3, box.top() + 4 + k * box.height() * 0.17, 6, box.height() * 0.09))
    _badge(p, QPointF(box.center().x(), box.bottom() - 9), "ZIP", QColor("#713f12"), 10)


def anim_unzip(p, r, t):
    anim_zip(p, r, t, unpack=True)


def anim_encrypt(p, r, t):
    """Текст файла превращается в «шум», сверху замок."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    page = QRectF(cx - ph * 0.55, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, BLUE, lines=0)
    k = _ease((math.sin(t * 1.5) + 1) / 2)
    import random
    rnd = random.Random(int(t * 6))
    for i in range(5):
        y = page.top() + page.height() * (0.3 + i * 0.12)
        txt = "".join(rnd.choice("01#%&@$*") for _ in range(7)) if k > 0.5 else ["Договор", "сумма 5000", "паспорт",
                                                                                "адрес", "телефон"][i]
        _txt(p, QRectF(page.left() + 4, y - 6, page.width() - 6, 12), txt, 9, QColor(255, 255, 255, 230), False,
             Qt.AlignLeft | Qt.AlignVCenter)
    p.save()
    p.translate(ph * 0.55, -ph * 0.05)
    p.scale(0.7, 0.7)
    p.translate(cx * (1 / 0.7 - 1), cy * (1 / 0.7 - 1))
    anim_lock(p, r, t if k > 0.5 else 0.0)
    p.restore()


def anim_decrypt(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    k = _ease((math.sin(t * 1.5) + 1) / 2)
    page = QRectF(cx - ph * 0.1, cy - ph / 2, ph * 0.72, ph)
    p.setOpacity(0.35 + 0.65 * k)
    _page(p, page, BLUE)
    p.setOpacity(1)
    p.save()
    p.translate(cx - ph * 0.45, cy)
    p.scale(0.7, 0.7)
    p.translate(-cx, -cy)
    anim_lock(p, r, t, unlock=True)
    p.restore()


def anim_shred(p, r, t):
    """Лист проходит через шредер и рассыпается полосками."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.55
    u = _cycle(t, 2.4)
    top = cy - ph * 1.1 + ph * 1.1 * _ease(u * 1.4)
    mid = cy + ph * 0.05
    p.save()
    p.setClipRect(QRectF(r.left(), r.top(), r.width(), mid - r.top()))
    _page(p, QRectF(cx - ph * 0.36, top, ph * 0.72, ph), BLUE)
    p.restore()
    cut = max(0.0, top + ph - mid)
    p.setPen(Qt.NoPen)
    for i in range(6):
        x = cx - ph * 0.36 + i * ph * 0.72 / 6
        wob = math.sin(t * 9 + i) * 1.5
        p.setBrush(BLUE.lighter(110 + i * 4))
        p.drawRect(QRectF(x + wob, mid + 4, ph * 0.72 / 6 - 2, min(cut, ph * 0.6)))
    p.setBrush(QColor("#334155"))
    p.drawRoundedRect(QRectF(cx - ph * 0.55, mid - 6, ph * 1.1, 12), 4, 4)
    p.setBrush(RED)
    p.drawEllipse(QPointF(cx + ph * 0.45, mid), 3, 3)


def anim_metaclean(p, r, t):
    """С фото стираются «скрытые» метки: GPS, камера, автор."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.62
    ph = QRectF(cx - s * 0.75, cy - s * 0.48, s * 1.1, s * 0.8)
    _photo(p, ph)
    tags = ["📍 GPS", "📷 Canon", "👤 автор"]
    u = _cycle(t, 3.0)
    for i, tg in enumerate(tags):
        gone = u > 0.25 + i * 0.2
        y = ph.top() + 4 + i * 15
        if gone:
            continue
        _badge(p, QPointF(ph.right() + 14, y + 7), tg, QColor(15, 23, 42, 210), 10)
    sx = ph.right() + 14 + math.sin(t * 7) * 14
    sy = ph.top() + 4 + min(2, int((u - 0.2) / 0.2)) * 15 + 7
    if 0.2 < u < 0.85:
        f = QFont("Segoe UI Emoji")
        f.setPixelSize(16)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(QPointF(sx - 8, sy + 6), "🧽")


def anim_compare(p, r, t):
    """Две страницы рядом: в правой загораются зелёные и красные правки."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.66
    a = QRectF(cx - ph * 0.8, cy - ph / 2, ph * 0.66, ph)
    b = QRectF(cx + ph * 0.14, cy - ph / 2, ph * 0.66, ph)
    for rr in (a, b):
        _page(p, rr, QColor("#f8fafc"), lines=0)
    k = _cycle(t, 2.8)
    p.setPen(Qt.NoPen)
    for i in range(5):
        y = a.top() + a.height() * (0.2 + i * 0.14)
        for rr, j in ((a, 0), (b, 1)):
            w = rr.width() * (0.7 if i % 2 else 0.55)
            col = QColor("#cbd5e1")
            if j == 1 and i == 1 and k > 0.25:
                col = GREEN
            if j == 1 and i == 3 and k > 0.5:
                col = RED
            p.setBrush(col)
            p.drawRoundedRect(QRectF(rr.left() + rr.width() * 0.12, y, w, rr.height() * 0.06), 2, 2)
    if k > 0.5:
        p.setPen(QPen(RED.darker(130), 1.5))
        y = b.top() + b.height() * (0.2 + 3 * 0.14) + b.height() * 0.03
        p.drawLine(QPointF(b.left() + b.width() * 0.1, y), QPointF(b.left() + b.width() * 0.8, y))
    _txt(p, QRectF(cx - 12, cy - 10, 24, 20), "⇄", 16)


def anim_compare_sheet(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.15, r.height() * 0.66
    g = QRectF(cx - W / 2, cy - H / 2, W, H)
    _grid(p, g, 4, 5)
    k = _cycle(t, 3.0)
    marks = [(1, 2, QColor("#fde047"), 0.15), (2, 4, QColor("#fde047"), 0.35), (3, 0, GREEN, 0.55)]
    p.setPen(Qt.NoPen)
    for rr_, cc_, col, at in marks:
        if k > at:
            p.setBrush(col)
            p.drawRect(_cell(g, 4, 5, rr_, cc_) if rr_ != 3 else QRectF(g.left() + 1, _cell(g, 4, 5, 3, 0).top(),
                                                                         g.width() - 2, g.height() / 4 - 2))
    if k > 0.75:
        p.setBrush(QColor(254, 202, 202))
        c = _cell(g, 4, 5, 1, 2)
        _badge(p, QPointF(c.center().x(), c.top() - 9), "было 5000", QColor(15, 23, 42, 220), 9)


def anim_wordcount(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.62
    page = QRectF(cx - ph * 0.85, cy - ph / 2, ph * 0.72, ph)
    _page(p, page, BLUE)
    n = int(1200 + 1800 * _ease(_cycle(t, 3.0)))
    _txt(p, QRectF(cx - ph * 0.05, cy - ph * 0.42, ph * 1.0, ph * 0.38), f"{n:,}".replace(",", " "), ph * 0.28)
    _txt(p, QRectF(cx - ph * 0.05, cy - ph * 0.02, ph * 1.0, ph * 0.2), "слов", ph * 0.16, QColor(255, 255, 255, 200), False)
    _txt(p, QRectF(cx - ph * 0.05, cy + ph * 0.2, ph * 1.0, ph * 0.2), f"⏱ {n // 180} мин", ph * 0.15, QColor("#bbf7d0"))


def anim_similar(p, r, t):
    """Одинаковые куски в двух текстах соединяются линиями."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.62
    a = QRectF(cx - ph * 0.85, cy - ph / 2, ph * 0.62, ph)
    b = QRectF(cx + ph * 0.23, cy - ph / 2, ph * 0.62, ph)
    _page(p, a, VIOLET, lines=0)
    _page(p, b, TEAL, lines=0)
    k = (math.sin(t * 2) + 1) / 2
    p.setPen(Qt.NoPen)
    pairs = [(0, 2), (2, 0), (3, 3)]
    for i in range(5):
        for rr in (a, b):
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawRoundedRect(QRectF(rr.left() + 6, rr.top() + rr.height() * (0.25 + i * 0.13), rr.width() - 14, 4), 2, 2)
    for ia, ib in pairs:
        ya = a.top() + a.height() * (0.25 + ia * 0.13) + 2
        yb = b.top() + b.height() * (0.25 + ib * 0.13) + 2
        p.setBrush(QColor("#fde047"))
        p.drawRoundedRect(QRectF(a.left() + 6, ya - 2, a.width() - 14, 4), 2, 2)
        p.drawRoundedRect(QRectF(b.left() + 6, yb - 2, b.width() - 14, 4), 2, 2)
        p.setPen(QPen(QColor(253, 224, 71, int(80 + 175 * k)), 1.5, Qt.DashLine))
        p.drawLine(QPointF(a.right() - 6, ya), QPointF(b.left() + 6, yb))
        p.setPen(Qt.NoPen)
    _badge(p, QPointF(cx, r.bottom() - 8), "совпадает 63%", RED.darker(110), 10)


def anim_clean(p, r, t):
    """Метла проходит по таблице: мусорные ячейки исчезают."""
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.15, r.height() * 0.66
    g = QRectF(cx - W / 2, cy - H / 2, W, H)
    _grid(p, g, 5, 4)
    u = _cycle(t, 2.6)
    bx = g.left() + g.width() * min(1.0, u * 1.3)
    p.setPen(Qt.NoPen)
    for rr_, cc_ in ((1, 1), (2, 3), (3, 0), (4, 2)):
        c = _cell(g, 5, 4, rr_, cc_)
        if c.center().x() > bx:
            p.setBrush(QColor("#fca5a5"))
            p.drawRect(c)
            _txt(p, c, "  ", 8)
    p.setBrush(QColor("#a16207"))
    p.drawRect(QRectF(bx - 2, g.top() - 14, 4, g.height() * 0.6))
    p.setBrush(QColor("#facc15"))
    p.drawRoundedRect(QRectF(bx - 10, g.top() + g.height() * 0.45 - 14, 20, 16), 3, 3)


def anim_tmerge(p, r, t):
    """Три маленькие таблицы съезжаются в одну большую."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.3
    k = _ease((math.sin(t * 1.4) + 1) / 2)
    cols = [GREEN, BLUE, ORANGE]
    for i, c in enumerate(cols):
        sx = cx - s * 1.9 + i * s * 1.3
        x = sx + (cx - s * 0.6 - sx) * k
        y = cy - s * 0.9 + (cy - s * 0.9 + i * s * 0.6 - (cy - s * 0.9)) * k
        g = QRectF(x, y, s * 1.2, s * 0.6 if k > 0.5 else s * 0.9)
        _grid(p, g, 2, 3, c.lighter(160), c)


def anim_tsplit(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.3
    k = _ease((math.sin(t * 1.4) + 1) / 2)
    cols = [GREEN, BLUE, ORANGE]
    for i, c in enumerate(cols):
        tx = cx - s * 1.9 + i * s * 1.3
        x = cx - s * 0.6 + (tx - (cx - s * 0.6)) * k
        y = cy - s * 0.9 + i * s * 0.6 * (1 - k)
        _grid(p, QRectF(x, y, s * 1.2, s * 0.6 + s * 0.3 * k), 2, 3, c.lighter(160), c)
    if k > 0.6:
        _txt(p, QRectF(cx - 60, r.bottom() - 18, 120, 16), "по менеджерам", 10)


def anim_dataconv(p, r, t):
    """Таблица ↔ { JSON } ↔ <XML> по кругу."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    stage = int(t / 1.6) % 3
    k = _ease((t % 1.6) / 0.5)
    labels = [("CSV", GREEN), ("{ JSON }", ORANGE), ("<XML>", VIOLET)]
    for j in (0, 1):
        idx = (stage + j) % 3
        name, col = labels[idx]
        op = (1 - k) if j == 0 else k
        dx = (-s * 0.5 * k) if j == 0 else (s * 0.5 * (1 - k))
        p.setOpacity(op)
        box = QRectF(cx - s * 0.7 + dx, cy - s * 0.45, s * 1.4, s * 0.9)
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(box, 8, 8)
        _txt(p, box, name, s * 0.24)
    p.setOpacity(1)


def anim_webtable(p, r, t):
    """Окно браузера, из него выезжает таблица."""
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.15, r.height() * 0.74
    win = QRectF(cx - W / 2, cy - H / 2, W, H)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#e2e8f0"))
    p.drawRoundedRect(win, 6, 6)
    p.setBrush(QColor("#94a3b8"))
    p.drawRect(QRectF(win.left(), win.top() + 12, W, 1))
    for i, c in enumerate((RED, ORANGE, GREEN)):
        p.setBrush(c)
        p.drawEllipse(QPointF(win.left() + 8 + i * 8, win.top() + 6), 2.5, 2.5)
    k = _ease(_cycle(t, 2.4) * 1.6)
    g = QRectF(win.left() + 10 + k * W * 0.35, win.top() + 20 + k * H * 0.25, W * 0.55, H * 0.5)
    _grid(p, g, 4, 3, QColor("#ffffff"), QColor("#16a34a"))
    if k > 0.9:
        _badge(p, QPointF(g.right() - 6, g.bottom() - 2), "XLSX", QColor("#166534"), 10)


def anim_search(p, r, t):
    """Лупа скользит по строкам документа, найденное подсвечивается."""
    cx, cy = r.center().x(), r.center().y()
    ph = r.height() * 0.7
    page = QRectF(cx - ph * 0.45, cy - ph / 2, ph * 0.9, ph)
    _page(p, page, QColor("#f8fafc"), lines=0)
    p.setPen(Qt.NoPen)
    u = _cycle(t, 2.8)
    hit = int(u * 5)
    for i in range(5):
        y = page.top() + page.height() * (0.2 + i * 0.14)
        p.setBrush(QColor("#cbd5e1"))
        p.drawRoundedRect(QRectF(page.left() + 8, y, page.width() * 0.75, 4), 2, 2)
        if i == 2 and hit >= 2:
            p.setBrush(QColor("#facc15"))
            p.drawRoundedRect(QRectF(page.left() + 20, y - 2, page.width() * 0.3, 8), 2, 2)
    lx = page.left() + page.width() * (0.3 + 0.35 * math.sin(t * 2.2))
    ly = page.top() + page.height() * (0.2 + min(hit, 4) * 0.14)
    p.setPen(QPen(QColor("#1e293b"), 3))
    p.setBrush(QColor(255, 255, 255, 60))
    p.drawEllipse(QPointF(lx, ly), ph * 0.14, ph * 0.14)
    p.drawLine(QPointF(lx + ph * 0.1, ly + ph * 0.1), QPointF(lx + ph * 0.22, ly + ph * 0.22))


def anim_queue(p, r, t):
    """Задания едут по конвейеру и получают галочки."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.26
    belt = QRectF(r.left() + 10, cy + s * 0.55, r.width() - 20, 6)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 70))
    p.drawRoundedRect(belt, 3, 3)
    for i in range(4):
        u = _cycle(t * 0.5 + i * 0.25, 1.0)
        x = r.left() + 10 + (r.width() - 20 - s) * u
        col = [BLUE, GREEN, ORANGE, VIOLET][i]
        _page(p, QRectF(x, cy - s * 0.6, s * 0.85, s * 1.1), col, lines=2)
        if u > 0.62:
            _badge(p, QPointF(x + s * 0.42, cy - s * 0.75), "✓", GREEN.darker(120), 10)
    gear = QPointF(cx, cy - s * 1.25)
    p.save()
    p.translate(gear)
    p.rotate(t * 90)
    p.setBrush(QColor("#e2e8f0"))
    for k in range(8):
        p.rotate(45)
        p.drawRect(QRectF(-2.5, -s * 0.42, 5, s * 0.2))
    p.drawEllipse(QPointF(0, 0), s * 0.3, s * 0.3)
    p.setBrush(QColor("#475569"))
    p.drawEllipse(QPointF(0, 0), s * 0.1, s * 0.1)
    p.restore()


def anim_history(p, r, t):
    """Стрелка отмены крутится назад, файл возвращается."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.62
    k = _ease((math.sin(t * 1.3) + 1) / 2)
    _page(p, QRectF(cx - s * 0.25, cy - s * 0.35, s * 0.5, s * 0.66), BLUE.lighter(100 + int(30 * k)))
    p.setPen(QPen(QColor(255, 255, 255, 230), 3, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    rr = QRectF(cx - s * 0.62, cy - s * 0.62, s * 1.24, s * 1.24)
    start = int((90 + 300 * k) * 16)
    p.drawArc(rr, start, int(-260 * 16))
    ang = math.radians(90 + 300 * k)
    tip = QPointF(cx + s * 0.62 * math.cos(ang), cy - s * 0.62 * math.sin(ang))
    p.setBrush(QColor("white"))
    p.setPen(Qt.NoPen)
    path = QPainterPath()
    path.moveTo(tip + QPointF(-6, -6))
    path.lineTo(tip + QPointF(6, -2))
    path.lineTo(tip + QPointF(-2, 7))
    path.closeSubpath()
    p.drawPath(path)


# ============================================================== этап 5: медиа, книги, печать, облако, проверка, языки

def _film(p, r: QRectF, col: QColor = QColor("#1e293b")):
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawRoundedRect(r, 4, 4)
    p.setBrush(QColor(255, 255, 255, 200))
    n = max(3, int(r.width() / 12))
    for i in range(n):
        x = r.left() + 4 + i * (r.width() - 8) / n
        p.drawRect(QRectF(x, r.top() + 2, 5, 4))
        p.drawRect(QRectF(x, r.bottom() - 6, 5, 4))


def _wave(p, cx, cy, w, h, t, col=QColor("#22d3ee"), n=18):
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    for i in range(n):
        a = h * (0.25 + 0.75 * abs(math.sin(t * 3 + i * 0.7)) * (0.6 + 0.4 * math.sin(i * 1.7)))
        x = cx - w / 2 + i * w / n
        p.drawRoundedRect(QRectF(x, cy - a / 2, w / n * 0.6, a), 2, 2)


def anim_mediaconv(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    k = _ease((math.sin(t * 1.6) + 1) / 2)
    _film(p, QRectF(cx - s * 1.5, cy - s * 0.42, s * 1.1, s * 0.84))
    p.setBrush(QColor("#e2e8f0"))
    tri = QPainterPath()
    tri.moveTo(cx - s * 1.05, cy - s * 0.2)
    tri.lineTo(cx - s * 1.05, cy + s * 0.2)
    tri.lineTo(cx - s * 0.75, cy)
    tri.closeSubpath()
    p.drawPath(tri)
    _arrow(p, QPointF(cx - s * 0.3, cy), QPointF(cx + s * 0.25, cy), QColor(255, 255, 255, 220))
    names = ["MP4", "GIF", "MP3"]
    _badge(p, QPointF(cx + s * 0.95, cy), names[int(t / 1.4) % 3], [BLUE, VIOLET, GREEN][int(t / 1.4) % 3], 14 + 4 * k)


def anim_media_audio(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    _film(p, QRectF(cx - s * 1.45, cy - s * 0.4, s * 0.95, s * 0.8))
    u = _cycle(t, 2.0)
    for i in range(3):
        v = (u + i / 3) % 1
        x = cx - s * 0.5 + v * s * 1.6
        p.setOpacity(1 - v)
        _txt(p, QRectF(x - 10, cy - s * 0.5 - 10 * math.sin(v * math.pi), 20, 20), "♪", 18, QColor("#fde047"))
    p.setOpacity(1)
    _wave(p, cx + s * 0.9, cy, s * 0.9, s * 0.7, t, GREEN, 10)


def anim_media_compress(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.6
    k = (math.sin(t * 2.2) + 1) / 2
    w, h = s * 1.4 * (1 - 0.35 * k), s * 0.8 * (1 - 0.35 * k)
    _film(p, QRectF(cx - w / 2, cy - h / 2, w, h))
    for sgn in (-1, 1):
        _arrow(p, QPointF(cx + sgn * s * 1.1, cy), QPointF(cx + sgn * (w / 2 + 6), cy), QColor(255, 255, 255, 210))
    _badge(p, QPointF(cx, r.bottom() - 10), f"{120 - 95 * k:.0f} МБ", GREEN.darker(120), 11)


def anim_media_trim(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.width() * 0.78, r.height() * 0.32
    bar = QRectF(cx - W / 2, cy - H / 2, W, H)
    _film(p, bar)
    k = _ease((math.sin(t * 1.4) + 1) / 2)
    a = bar.left() + W * (0.1 + 0.15 * k)
    b = bar.right() - W * (0.1 + 0.15 * k)
    p.setBrush(QColor(15, 23, 42, 170))
    p.drawRect(QRectF(bar.left(), bar.top(), a - bar.left(), H))
    p.drawRect(QRectF(b, bar.top(), bar.right() - b, H))
    p.setBrush(QColor("#facc15"))
    for x in (a, b):
        p.drawRoundedRect(QRectF(x - 3, bar.top() - 8, 6, H + 16), 2, 2)
    _txt(p, QRectF(cx - 60, bar.bottom() + 6, 120, 16), "0:12 — 0:48", 11)


def anim_transcribe(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    _wave(p, cx - s * 0.9, cy, s * 1.1, s * 0.8, t)
    page = QRectF(cx + s * 0.25, cy - s * 0.65, s * 0.95, s * 1.3)
    _page(p, page, QColor("#f8fafc"), lines=0)
    n = int(_cycle(t, 2.5) * 6)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#64748b"))
    for i in range(n):
        p.drawRoundedRect(QRectF(page.left() + 6, page.top() + 10 + i * 9, page.width() * (0.75 if i % 2 else 0.6), 4), 2, 2)


def anim_subtitles(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.25, r.height() * 0.72
    scr = QRectF(cx - W / 2, cy - H / 2, W, H)
    _photo(p, scr)
    words = ["Привет", "это", "субтитры"]
    k = int(t * 2.2) % 4
    txt = " ".join(words[:k])
    if txt:
        _badge(p, QPointF(cx, scr.bottom() - 14), txt, QColor(0, 0, 0, 200), 12)


def anim_tts(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    _page(p, QRectF(cx - s * 1.3, cy - s * 0.65, s * 0.95, s * 1.3), BLUE)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#e2e8f0"))
    sp = QPainterPath()
    x0 = cx + s * 0.05
    sp.moveTo(x0, cy - s * 0.18)
    sp.lineTo(x0 + s * 0.2, cy - s * 0.18)
    sp.lineTo(x0 + s * 0.45, cy - s * 0.42)
    sp.lineTo(x0 + s * 0.45, cy + s * 0.42)
    sp.lineTo(x0 + s * 0.2, cy + s * 0.18)
    sp.lineTo(x0, cy + s * 0.18)
    sp.closeSubpath()
    p.drawPath(sp)
    p.setBrush(Qt.NoBrush)
    for i in range(3):
        a = (math.sin(t * 4 - i) + 1) / 2
        p.setPen(QPen(QColor(255, 255, 255, int(80 + 175 * a)), 2.5, Qt.SolidLine, Qt.RoundCap))
        rr = s * (0.6 + i * 0.25)
        p.drawArc(QRectF(x0 + s * 0.45 - rr, cy - rr, rr * 2, rr * 2), -40 * 16, 80 * 16)


def anim_ebook(p, r, t):
    """Книжка перелистывается, на обложке меняется формат."""
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.62
    left = QRectF(cx - s * 0.75, cy - s * 0.5, s * 0.75, s)
    right = QRectF(cx, cy - s * 0.5, s * 0.75, s)
    p.setPen(Qt.NoPen)
    for rr in (left, right):
        p.setBrush(QColor("#f8fafc"))
        p.drawRect(rr)
        p.setBrush(QColor("#cbd5e1"))
        for i in range(5):
            p.drawRect(QRectF(rr.left() + 8, rr.top() + 12 + i * s * 0.15, rr.width() - 16, 3))
    k = _cycle(t, 1.8)
    w = right.width() * math.cos(k * math.pi)
    p.setBrush(QColor("#e2e8f0") if w > 0 else QColor("#cbd5e1"))
    p.drawRect(QRectF(cx, right.top(), w, right.height()) if w > 0 else QRectF(cx + w, right.top(), -w, right.height()))
    fmt = ["EPUB", "FB2", "PDF", "MOBI"][int(t / 1.8) % 4]
    _badge(p, QPointF(cx, r.bottom() - 8), fmt, ORANGE.darker(120), 10)


def anim_reader(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 0.85, r.height() * 0.9
    dev = QRectF(cx - W / 2, cy - H / 2, W, H)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#1f2937"))
    p.drawRoundedRect(dev, 8, 8)
    scr = dev.adjusted(6, 8, -6, -14)
    p.setBrush(QColor("#f5ecd7"))
    p.drawRect(scr)
    off = (t * 8) % 9
    p.save()
    p.setClipRect(scr)
    p.setBrush(QColor("#7c6a4f"))
    for i in range(10):
        y = scr.top() + 6 + i * 9 - off
        p.drawRect(QRectF(scr.left() + 6, y, scr.width() * (0.8 if i % 4 else 0.55), 3))
    p.restore()
    p.setBrush(QColor("#94a3b8"))
    p.drawEllipse(QPointF(cx, dev.bottom() - 7), 3, 3)


def anim_nup(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.7
    sheet = QRectF(cx - s * 0.5, cy - s * 0.5, s, s * 0.72)
    sheet.moveTop(cy - sheet.height() / 2)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f8fafc"))
    p.drawRect(sheet)
    n = [2, 4][int(t / 1.8) % 2]
    cols, rows = (2, 1) if n == 2 else (2, 2)
    for i in range(n):
        c, rr = i % cols, i // cols
        cell = QRectF(sheet.left() + 4 + c * (sheet.width() - 8) / cols, sheet.top() + 4 + rr * (sheet.height() - 8) / rows,
                      (sheet.width() - 8) / cols - 4, (sheet.height() - 8) / rows - 4)
        _page(p, cell, [BLUE, RED, GREEN, ORANGE][i], fold=False, lines=2)
    _badge(p, QPointF(cx, r.bottom() - 8), f"{n} на листе", QColor("#334155"), 10)


def anim_booklet(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.62
    k = _ease((math.sin(t * 1.3) + 1) / 2)
    ang = 80 * k
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f1f5f9"))
    p.drawRect(QRectF(cx, cy - s * 0.5, s * 0.7, s))
    p.save()
    p.translate(cx, cy)
    p.scale(math.cos(math.radians(ang)), 1)
    p.setBrush(QColor("#e2e8f0"))
    p.drawRect(QRectF(-s * 0.7, -s * 0.5, s * 0.7, s))
    p.setBrush(QColor("#94a3b8"))
    for i in range(4):
        p.drawRect(QRectF(-s * 0.6, -s * 0.38 + i * s * 0.2, s * 0.5, 3))
    p.restore()
    p.setBrush(QColor("#475569"))
    p.drawRect(QRectF(cx - 1, cy - s * 0.5, 2, s))
    for y in (cy - s * 0.25, cy + s * 0.25):
        p.drawRect(QRectF(cx - 3, y - 4, 6, 8))


def anim_printer(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    u = _cycle(t, 1.6)
    paper_y = cy - s * 0.9 + u * s * 1.4
    _page(p, QRectF(cx - s * 0.45, paper_y, s * 0.9, s * 0.9), QColor("#f8fafc"), lines=3, line_col=QColor("#94a3b8"))
    body = QRectF(cx - s * 0.9, cy - s * 0.35, s * 1.8, s * 0.75)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#475569"))
    p.drawRoundedRect(body, 8, 8)
    p.setBrush(QColor("#1e293b"))
    p.drawRect(QRectF(cx - s * 0.55, cy + s * 0.12, s * 1.1, 4))
    p.setBrush(GREEN if int(t * 3) % 2 else GREEN.darker(160))
    p.drawEllipse(QPointF(body.right() - 12, body.top() + 12), 3.5, 3.5)


def anim_scanner(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    W, H = r.height() * 1.25, r.height() * 0.55
    bed = QRectF(cx - W / 2, cy - H / 2, W, H)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#334155"))
    p.drawRoundedRect(bed, 6, 6)
    glass = bed.adjusted(8, 8, -8, -8)
    p.setBrush(QColor("#f8fafc"))
    p.drawRect(glass)
    u = (math.sin(t * 1.8) + 1) / 2
    x = glass.left() + glass.width() * u
    p.setBrush(QColor(34, 211, 238, 140))
    p.drawRect(QRectF(x - 3, glass.top(), 6, glass.height()))
    p.setBrush(QColor("#94a3b8"))
    for i in range(4):
        p.drawRect(QRectF(glass.left() + 8, glass.top() + 8 + i * 8, min(glass.width() * 0.7, x - glass.left() - 8), 3))


def anim_cloud(p, r, t):
    cx, cy = r.center().x(), r.center().y() - 6
    s = r.height() * 0.32
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#e0f2fe"))
    for dx, dy, rr in ((-s * 0.7, 0.1 * s, s * 0.55), (0, -s * 0.25, s * 0.75), (s * 0.75, 0.1 * s, s * 0.55)):
        p.drawEllipse(QPointF(cx + dx, cy + dy), rr, rr)
    p.drawRect(QRectF(cx - s * 1.2, cy + s * 0.1, s * 2.4, s * 0.55))
    u = _cycle(t, 1.5)
    y = cy + s * 2.0 - u * s * 2.0
    p.setOpacity(1 - u)
    _page(p, QRectF(cx - s * 0.25, y, s * 0.5, s * 0.65), BLUE, lines=0)
    p.setOpacity(1)
    _arrow(p, QPointF(cx, cy + s * 0.55), QPointF(cx, cy - s * 0.1), QColor("#0369a1"))


def anim_spell(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    words = [("Карова", "Корова"), ("дароге", "дороге")]
    k = _cycle(t, 3.0)
    for i, (bad, good) in enumerate(words):
        y = cy - 18 + i * 26
        fixed = k > 0.4 + i * 0.25
        txt = good if fixed else bad
        _txt(p, QRectF(cx - 70, y - 11, 140, 22), txt, 16, QColor("#bbf7d0") if fixed else QColor("white"))
        if not fixed:
            p.setPen(QPen(RED, 2))
            path = QPainterPath()
            x0 = cx - 34
            path.moveTo(x0, y + 10)
            for j in range(14):
                path.lineTo(x0 + j * 5, y + (12 if j % 2 else 9))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)


def anim_style(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.6
    page = QRectF(cx - s * 0.9, cy - s * 0.5, s * 1.1, s)
    _page(p, page, QColor("#f8fafc"), lines=0)
    p.setPen(Qt.NoPen)
    k = _cycle(t, 3.0)
    for i in range(5):
        y = page.top() + page.height() * (0.18 + i * 0.15)
        p.setBrush(QColor("#cbd5e1"))
        p.drawRoundedRect(QRectF(page.left() + 8, y, page.width() * 0.75, 4), 2, 2)
        if i in (1, 3) and k < 0.6:
            p.setBrush(QColor(45, 212, 191, 160))
            p.drawRoundedRect(QRectF(page.left() + 14, y - 2, page.width() * 0.3, 8), 2, 2)
    score = 4 + 5 * min(1, k / 0.6)
    _badge(p, QPointF(cx + s * 0.6, cy), f"{score:.1f}/10", GREEN.darker(110) if score > 7 else ORANGE.darker(110), 12)


def anim_gost(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.72
    page = QRectF(cx - s * 0.36, cy - s * 0.5, s * 0.72, s)
    _page(p, page, QColor("#f8fafc"), fold=False, lines=0)
    k = _ease((math.sin(t * 1.4) + 1) / 2)
    left = page.left() + 6 + 8 * k
    p.setPen(QPen(QColor("#ef4444" if k < 0.5 else "#22c55e"), 1, Qt.DashLine))
    p.drawLine(QPointF(left, page.top() + 4), QPointF(left, page.bottom() - 4))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#475569"))
    for i in range(7):
        y = page.top() + 10 + i * (page.height() - 20) / 7
        x = left + (10 if i % 3 == 0 else 2)
        p.drawRect(QRectF(x, y, page.right() - 6 - x, 3))
    _badge(p, QPointF(page.right() + 22, page.top() + 12), "14 пт", BLUE, 10)
    _badge(p, QPointF(page.right() + 22, page.top() + 32), "1,5", VIOLET, 10)


def anim_translate(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    s = r.height() * 0.5
    pairs = [("Привет", "Hello"), ("Договор", "Contract"), ("Мир", "World")]
    i = int(t / 1.6) % 3
    k = _ease((t % 1.6) / 0.8)
    _badge(p, QPointF(cx - s * 0.75, cy), pairs[i][0], BLUE, 13)
    p.setOpacity(k)
    _badge(p, QPointF(cx + s * 0.85, cy), pairs[i][1], GREEN.darker(110), 13)
    p.setOpacity(1)
    _txt(p, QRectF(cx - 12, cy - 12, 24, 24), "🌐", 18)


def anim_translit(p, r, t):
    cx, cy = r.center().x(), r.center().y()
    src, dst = "Щукин", "Shchukin"
    k = _cycle(t, 2.4)
    n = int(min(1, k * 1.4) * len(src))
    shown = translit_preview(src[:n]) + src[n:]
    _txt(p, QRectF(cx - 80, cy - 26, 160, 24), src, 18, QColor(255, 255, 255, 200))
    _txt(p, QRectF(cx - 80, cy + 2, 160, 24), shown, 18, QColor("#bbf7d0"))


def translit_preview(s: str) -> str:
    m = {"Щ": "Shch", "у": "u", "к": "k", "и": "i", "н": "n"}
    return "".join(m.get(c, c) for c in s)

ANIMS = {
    "office_to_pdf": anim_doc2pdf, "pdf_to_word": anim_pdf2doc, "pdf_to_excel": anim_pdf2xls,
    "images_to_pdf": anim_img2pdf, "pdf_to_images": anim_pdf2img, "office_any": anim_formats,
    "to_txt": anim_text, "txt_to_word": anim_txt2doc, "excel_csv": anim_csv,
    "pdf_merge": anim_merge, "pdf_split": anim_split, "pdf_rotate": anim_rotate, "pdf_pages": anim_pages,
    "pdf_compress": anim_compress, "pdf_protect": anim_lock, "pdf_unprotect": anim_unlock,
    "pdf_watermark": anim_watermark, "pdf_numbers": anim_numbers, "pdf_extract_images": anim_extractimg,
    "pdf_extract_text": anim_text, "pdf_info": anim_info, "ai_text": anim_ai, "ai_chat": anim_chat,
    "word_editor": anim_write, "sheet_editor": anim_sheet, "slides_editor": anim_slides, "templates": anim_form,
    "autofill": anim_idcard, "mail_merge": anim_mail, "slides_from_doc": anim_doc2slides,
    "slides_from_table": anim_table2slides, "slides_export": anim_film,
    "ocr": anim_ocr, "img_convert": anim_imgconvert, "img_compress": anim_imgcompress, "img_resize": anim_imgresize,
    "img_crop": anim_imgcrop, "img_rotate": anim_imgrotate, "img_bg_remove": anim_bgremove,
    "qr_make": anim_qrmake, "qr_read": anim_qrread, "labels": anim_labels,
    "stamp_pages": anim_stamp, "sign_word": anim_signword, "pdf_editor": anim_pdfedit,
    "files_rename": anim_rename, "files_dupes": anim_dupes, "files_sort": anim_sort, "archive_make": anim_zip,
    "archive_extract": anim_unzip, "file_encrypt": anim_encrypt, "file_decrypt": anim_decrypt,
    "file_shred": anim_shred, "meta_clean": anim_metaclean, "compare_docs": anim_compare,
    "compare_sheets": anim_compare_sheet, "text_stats": anim_wordcount, "text_similarity": anim_similar,
    "data_clean": anim_clean, "data_merge": anim_tmerge, "data_split": anim_tsplit, "data_convert": anim_dataconv,
    "web_tables": anim_webtable, "file_search": anim_search, "batch_queue": anim_queue, "history": anim_history,
    "media_convert": anim_mediaconv, "media_audio": anim_media_audio, "media_compress": anim_media_compress,
    "media_trim": anim_media_trim, "audio_transcribe": anim_transcribe, "media_subtitles": anim_subtitles,
    "tts": anim_tts, "ebook_convert": anim_ebook, "ebook_reader": anim_reader, "print_nup": anim_nup,
    "print_booklet": anim_booklet, "print_batch": anim_printer, "scanner": anim_scanner, "cloud_save": anim_cloud,
    "spell_check": anim_spell, "style_check": anim_style, "gost_check": anim_gost, "doc_translate": anim_translate,
    "translit": anim_translit,
}


def draw_anim(p: QPainter, key: str, r: QRectF, t: float, emoji: str = "✨"):
    fn = ANIMS.get(key)
    p.save()
    try:
        if fn:
            fn(p, r, t)
        else:
            anim_soon(p, r, t, emoji)
    finally:
        p.restore()


# ============================================================== 3D-плитка

class AnimTile(QWidget):
    clicked = Signal()

    def __init__(self, key: str, title: str, subtitle: str, group: str, emoji: str = "✨", soon: bool = False,
                 colors: tuple[QColor, QColor] | None = None, big: bool = False, delay: float = 0.0, desc: str = ""):
        super().__init__()
        self.key, self.title, self.subtitle, self.group, self.emoji, self.soon = key, title, subtitle, group, emoji, soon
        self.colors = colors or group_colors(group)
        self.big = big
        self.desc = desc
        self.setFixedSize(488 if big else 236, 212)
        self.appear = 0.0
        self.appear_at = time.perf_counter() + delay
        self.ripple: tuple[float, float, float] | None = None
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.t = 0.0
        self.phase = (hash(key) % 100) / 100 * 6.28
        self.hover = 0.0
        self.target_hover = 0.0
        self.mx, self.my = 0.5, 0.5
        self.tx, self.ty = 0.0, 0.0
        self.press = 0.0
        ticker().tick.connect(self._tick)

    def sizeHint(self):
        return QSize(self.width(), 212)

    def set_width(self, w: int):
        self.setFixedSize(max(236, int(w)), 212)

    def _tick(self, t):
        if not self.isVisible():
            return
        speed = 1.0 + 2.2 * self.hover + 3.0 * self.press      # при наведении и нажатии иконка «оживает»
        self.t += 0.033 * speed
        self.hover += (self.target_hover - self.hover) * 0.15
        goal_x = (self.my - 0.5) * -14 * self.hover
        goal_y = (self.mx - 0.5) * 18 * self.hover
        self.tx += (goal_x - self.tx) * 0.2
        self.ty += (goal_y - self.ty) * 0.2
        self.press *= 0.85
        if time.perf_counter() >= self.appear_at:
            self.appear += (1.0 - self.appear) * 0.12
        self.update()

    def enterEvent(self, e):
        self.target_hover = 1.0

    def leaveEvent(self, e):
        self.target_hover = 0.0

    def mouseMoveEvent(self, e):
        self.mx = e.position().x() / max(1, self.width())
        self.my = e.position().y() / max(1, self.height())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press = 1.0

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.ripple = (e.position().x(), e.position().y(), time.perf_counter())
            QTimer.singleShot(140, self.clicked.emit)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        d = dark()
        W, H = self.width(), self.height()
        if self.appear < 0.01:
            return
        p.setOpacity(min(1.0, self.appear))
        float_y = math.sin(self.t * 1.2 + self.phase) * 3.5 - 6 * self.hover + (1 - self.appear) * 30
        scale = 1 + 0.03 * self.hover - 0.03 * self.press
        card = QRectF(12, 12, W - 24, H - 30)
        c1, c2 = self.colors

        # тень под плиткой (уходит дальше, когда плитка «поднимается»)
        sh = QRadialGradient(QPointF(W / 2 - self.ty * 1.5, H - 14), W * 0.42)
        sh.setColorAt(0, QColor(0, 0, 0, 120 if d else 60))
        sh.setColorAt(1, QColor(0, 0, 0, 0))
        p.save()
        p.translate(0, 0)
        p.scale(1, 0.18)
        p.setPen(Qt.NoPen)
        p.setBrush(sh)
        p.drawEllipse(QPointF(W / 2 - self.ty * 1.5, (H - 14) / 0.18), W * 0.40 * (1 - 0.15 * self.hover), W * 0.40)
        p.restore()

        # 3D-наклон
        tr = QTransform()
        tr.translate(W / 2, H / 2 + float_y)
        tr.rotate(self.tx, Qt.XAxis, 700)
        tr.rotate(self.ty, Qt.YAxis, 700)
        tr.scale(scale, scale)
        tr.translate(-W / 2, -H / 2)
        p.setTransform(tr)

        # цветное свечение вокруг плитки при наведении
        if self.hover > 0.02:
            halo = QRadialGradient(card.center(), card.width() * 0.75)
            hc = QColor(c1)
            hc.setAlpha(int(110 * self.hover))
            halo.setColorAt(0, hc)
            hc2 = QColor(c2)
            hc2.setAlpha(0)
            halo.setColorAt(1, hc2)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawRoundedRect(card.adjusted(-12, -12, 12, 12), 30, 30)
        # стекло
        g = QLinearGradient(card.topLeft(), card.bottomRight())
        if d:
            g.setColorAt(0, QColor(40, 46, 80, 235))
            g.setColorAt(1, QColor(22, 26, 48, 235))
        else:
            g.setColorAt(0, QColor(255, 255, 255, 245))
            g.setColorAt(1, QColor(236, 241, 255, 245))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(card, 20, 20)
        # цветная рамка-градиент
        bg = QLinearGradient(card.topLeft(), card.bottomRight())
        a1, a2 = QColor(c1), QColor(c2)
        a1.setAlpha(int(90 + 140 * self.hover))
        a2.setAlpha(int(40 + 120 * self.hover))
        bg.setColorAt(0, a1)
        bg.setColorAt(1, a2)
        p.setPen(QPen(QBrush(bg), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(card.adjusted(0.8, 0.8, -0.8, -0.8), 20, 20)

        # сцена анимации
        if self.big:
            stage = QRectF(card.left() + 14, card.top() + 14, card.width() * 0.5, card.height() - 28)
        else:
            stage = QRectF(card.left() + 14, card.top() + 14, card.width() - 28, 96)
        sg = QLinearGradient(stage.topLeft(), stage.bottomRight())
        s1, s2 = QColor(c1), QColor(c2)
        s1.setAlpha(200 if not self.soon else 70)
        s2.setAlpha(200 if not self.soon else 70)
        sg.setColorAt(0, s1)
        sg.setColorAt(1, s2)
        p.setPen(Qt.NoPen)
        p.setBrush(sg)
        p.drawRoundedRect(stage, 14, 14)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(stage, 14, 14)
        p.setClipPath(clip)
        # блик стекла, следует за мышью
        glare = QRadialGradient(QPointF(stage.left() + stage.width() * self.mx, stage.top() + stage.height() * self.my),
                                stage.width() * 0.7)
        glare.setColorAt(0, QColor(255, 255, 255, int(40 + 50 * self.hover)))
        glare.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(stage, glare)
        if self.soon:
            p.setOpacity(0.85)
        draw_anim(p, self.key, stage.adjusted(6, 6, -6, -6), self.t, self.emoji)
        p.restore()

        # подписи
        f = QFont("Segoe UI")
        f.setPixelSize(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#f1f5f9") if d else QColor("#111827"))
        if self.big:
            f.setPixelSize(19)
            p.setFont(f)
            tx = stage.right() + 16
            p.drawText(QRectF(tx, card.top() + 22, card.right() - tx - 14, 54),
                       Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.title)
            f.setPixelSize(12)
            f.setBold(False)
            p.setFont(f)
            p.setPen(QColor("#cbd5e1") if d else QColor("#475569"))
            p.drawText(QRectF(tx, card.top() + 80, card.right() - tx - 14, card.height() - 96),
                       Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.desc)
            self._draw_ripple(p, card)
            return
        tr_rect = QRectF(card.left() + 16, stage.bottom() + 10, card.width() - 32, 40)
        p.drawText(tr_rect, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.title)
        if self.subtitle:
            f.setPixelSize(11)
            f.setBold(False)
            p.setFont(f)
            p.setPen(QColor("#94a3b8") if d else QColor("#64748b"))
            p.drawText(QRectF(card.left() + 16, card.bottom() - 22, card.width() - 32, 16),
                       Qt.AlignLeft | Qt.AlignVCenter, self.subtitle)
        if self.soon:
            _badge(p, QPointF(card.right() - 40, card.top() + 4), "скоро", QColor(100, 116, 139, 230), 10)
        self._draw_ripple(p, card)

    def _draw_ripple(self, p: QPainter, card: QRectF):
        if not self.ripple:
            return
        x, y, t0 = self.ripple
        age = time.perf_counter() - t0
        if age > 0.6:
            self.ripple = None
            return
        clip = QPainterPath()
        clip.addRoundedRect(card, 20, 20)
        p.setClipPath(clip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, int(90 * (1 - age / 0.6))))
        p.drawEllipse(QPointF(x, y), 20 + age * 700, 20 + age * 700)


class AnimIcon(QWidget):
    """Та же анимация, что на плитке, — для заголовка окна инструмента."""

    def __init__(self, key: str, group: str, emoji: str = "✨", size: int = 64, colors=None):
        super().__init__()
        self.key, self.group, self.emoji = key, group, emoji
        self.colors = colors or group_colors(group)
        self.setFixedSize(int(size * 1.5), size)
        self.t = 0.0
        self.hover = 0.0
        self.target = 0.0
        self.bounce = 0.0
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)
        ticker().tick.connect(self._tick)

    def enterEvent(self, e):
        self.target = 1.0

    def leaveEvent(self, e):
        self.target = 0.0

    def mousePressEvent(self, e):
        self.bounce = 1.0

    def _tick(self, t):
        if self.isVisible():
            self.hover += (self.target - self.hover) * 0.15
            self.bounce *= 0.88
            self.t += 0.033 * (1.0 + 2.0 * self.hover + 4.0 * self.bounce)
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c1, c2 = self.colors
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        k = 1.0 - 0.08 * math.sin(min(1.0, self.bounce) * math.pi) + 0.03 * self.hover
        p.translate(r.center())
        p.scale(k, k)
        p.translate(-r.center())
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, c1)
        g.setColorAt(1, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 14, 14)
        clip = QPainterPath()
        clip.addRoundedRect(r, 14, 14)
        p.setClipPath(clip)
        draw_anim(p, self.key, r.adjusted(4, 4, -4, -4), self.t, self.emoji)


class GlowFrame(QWidget):
    """Рамка с бегущим цветным свечением — для главной строки ИИ."""

    def __init__(self, child: QWidget):
        super().__init__()
        from PySide6.QtWidgets import QVBoxLayout
        lay = QVBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.addWidget(child)
        self.t = 0.0
        ticker().tick.connect(self._tick)

    def _tick(self, t):
        if self.isVisible():
            self.t = t
            self.update()

    def paintEvent(self, e):
        from PySide6.QtGui import QConicalGradient
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QConicalGradient(r.center(), (self.t * 60) % 360)
        for i, c in enumerate(("#4f7cff", "#a855f7", "#ec4899", "#f59e0b", "#22c55e", "#06b6d4", "#4f7cff")):
            g.setColorAt(i / 6, QColor(c))
        p.setPen(QPen(QBrush(g), 3))
        p.setBrush(QColor(20, 24, 45, 230) if dark() else QColor(255, 255, 255, 240))
        p.drawRoundedRect(r, 18, 18)


class GradientTitle(QWidget):
    """Крупный заголовок с переливающимся градиентом, как на лендингах."""

    def __init__(self, text: str, size: int = 40):
        super().__init__()
        self.text, self.size = text, size
        self.t = 0.0
        self.setMinimumHeight(int(size * 1.35))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        ticker().tick.connect(self._tick)

    def _tick(self, t):
        if self.isVisible():
            self.t = t
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont("Segoe UI")
        f.setPixelSize(self.size)
        f.setWeight(QFont.Black)
        path = QPainterPath()
        path.addText(QPointF(0, self.size), f, self.text)
        br = path.boundingRect()
        off = (self.t * 80) % (br.width() * 2)
        g = QLinearGradient(QPointF(-off, 0), QPointF(br.width() * 2 - off, 0))
        g.setSpread(QLinearGradient.RepeatSpread)
        cols = ("#818cf8", "#c084fc", "#f472b6", "#fb923c", "#818cf8") if dark() else \
               ("#4f46e5", "#9333ea", "#db2777", "#ea580c", "#4f46e5")
        for i, c in enumerate(cols):
            g.setColorAt(i / (len(cols) - 1), QColor(c))
        p.fillPath(path, QBrush(g))


class Toast(QWidget):
    """Всплывающее уведомление в правом нижнем углу."""

    def __init__(self, parent: QWidget, text: str, ms: int = 3500):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout, QLabel
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lab = QLabel(text)
        lab.setStyleSheet("color: white; background: transparent; font-weight: 600;")
        lab.setWordWrap(True)
        lab.setMaximumWidth(380)
        lay.addWidget(lab)
        self.adjustSize()
        self.t0 = time.perf_counter()
        self.ms = ms
        self._place()
        self.show()
        self.raise_()
        ticker().tick.connect(self._tick)

    def _place(self):
        par = self.parentWidget()
        age = time.perf_counter() - self.t0
        k = _ease(min(1.0, age / 0.35))
        self.move(par.width() - self.width() - 24, int(par.height() - (self.height() + 24) * k))

    def _tick(self, t):
        age = time.perf_counter() - self.t0
        if age * 1000 > self.ms:
            try:
                ticker().tick.disconnect(self._tick)
            except Exception:
                pass
            self.deleteLater()
            return
        self._place()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(QPointF(0, 0), QPointF(self.width(), self.height()))
        g.setColorAt(0, QColor("#4f46e5"))
        g.setColorAt(1, QColor("#9333ea"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)
