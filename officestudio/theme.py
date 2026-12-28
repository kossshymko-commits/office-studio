"""Темы оформления: готовые палитры и акцентный цвет."""
from __future__ import annotations

from PySide6.QtGui import QColor

from .core import get_setting

PALETTES = {
    "aurora": {"title": "Аврора", "dark": True, "bg": ("#0b1020", "#111633", "#1a1030"),
               "blobs": ["#4f46e5", "#06b6d4", "#db2777", "#22c55e"], "base": "#0d1020"},
    "neon": {"title": "Неон", "dark": True, "bg": ("#05060f", "#0a0f24", "#1b0630"),
             "blobs": ["#ff2bd6", "#00e5ff", "#7c3aed", "#a3ff12"], "base": "#06070f"},
    "graphite": {"title": "Графит", "dark": True, "bg": ("#0e0f12", "#16181d", "#1c1f26"),
                 "blobs": ["#475569", "#64748b", "#f59e0b", "#334155"], "base": "#101216"},
    "light": {"title": "Светлая", "dark": False, "bg": ("#f5f7ff", "#eef1fb", "#fbf0fa"),
              "blobs": ["#818cf8", "#22d3ee", "#f472b6", "#86efac"], "base": "#eef2fb"},
}

ACCENTS = {"Индиго": "#6366f1", "Бирюза": "#06b6d4", "Изумруд": "#10b981", "Коралл": "#f43f5e",
           "Янтарь": "#f59e0b", "Фиолет": "#a855f7", "Небо": "#3b82f6"}


def palette_id() -> str:
    pid = get_setting("palette", "")
    if pid in PALETTES:
        return pid
    return "light" if get_setting("theme", "dark") == "light" else "aurora"


def palette() -> dict:
    return PALETTES[palette_id()]


def is_dark() -> bool:
    return palette()["dark"]


def accent() -> QColor:
    default = "#22d3ee" if palette_id() == "neon" else "#f59e0b" if palette_id() == "graphite" else "#6366f1"
    return QColor(get_setting("accent", "") or default)


def _hex(c: QColor) -> str:
    return c.name()


def tint(c: QColor, k: float) -> QColor:
    """Смешивает цвет с белым: k=0 — сам цвет, k=1 — белый."""
    return QColor(int(c.red() + (255 - c.red()) * k), int(c.green() + (255 - c.green()) * k),
                  int(c.blue() + (255 - c.blue()) * k))


def accent2() -> QColor:
    """Второй цвет градиента: акцент со сдвигом оттенка."""
    a = accent()
    h, s, l, _ = a.getHslF()
    c = QColor()
    c.setHslF(((h if h >= 0 else 0) + 0.11) % 1.0, min(1.0, s), l)
    return c


def restyle(qss: str) -> str:
    """Подставляет в оформление цвета выбранной палитры и акцента."""
    pal = palette()
    a, a2 = accent(), accent2()
    rep = {
        "#6366f1": _hex(a), "#4f46e5": _hex(a.darker(115)), "#818cf8": _hex(tint(a, 0.25)),
        "#a5b4fc": _hex(tint(a, 0.45)), "#a855f7": _hex(a2), "#9333ea": _hex(a2.darker(115)),
        "#c084fc": _hex(tint(a2, 0.3)),
    }
    if pal["dark"]:
        rep.update({"#0b1020": pal["bg"][0], "#111633": pal["bg"][1], "#1a1030": pal["bg"][2]})
    else:
        rep.update({"#c7d2fe": _hex(tint(a, 0.65)), "#eef0ff": _hex(tint(a, 0.92)), "#e0e7ff": _hex(tint(a, 0.85))})
    out = qss
    for k, v in rep.items():
        out = out.replace(k, v).replace(k.upper(), v)
    return out
