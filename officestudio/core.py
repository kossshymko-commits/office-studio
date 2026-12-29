"""Ядро Office Studio: настройки, пути, реестр инструментов, общие помощники."""
from __future__ import annotations

import json
import os
import re
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

APP_NAME = "Office Studio"
APP_VERSION = "5.0.0"

# ---------------------------------------------------------------- пути

def app_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path.home() / ".config"
    d = base / "OfficeStudio"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resource_dir() -> Path:
    """Папка с ресурсами (работает и в собранном .exe)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def plugins_dir() -> Path:
    d = app_data_dir() / "plugins"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- настройки

DEFAULT_SETTINGS: dict[str, Any] = {
    "theme": "dark",
    "ai_provider": "gemini",
    "ai_keys": {},            # provider -> key
    "ai_models": {},          # provider -> model
    "ai_base_urls": {},       # provider -> base url (для OpenAI-совместимых)
    "ai_autorun": True,       # ИИ сразу запускает инструмент после настройки
    "office_engine": "auto",  # auto | msoffice | libreoffice
    "soffice_path": "",
    "output_mode": "same",    # same | folder
    "output_folder": "",
    "recent_files": [],
    "recent_outputs": [],
    "open_after": True,
}

_settings_lock = threading.Lock()
_settings: dict[str, Any] | None = None


def settings_path() -> Path:
    return app_data_dir() / "settings.json"


def load_settings() -> dict[str, Any]:
    global _settings
    with _settings_lock:
        if _settings is None:
            data = dict(DEFAULT_SETTINGS)
            try:
                data.update(json.loads(settings_path().read_text("utf-8")))
            except Exception:
                pass
            _settings = data
        return _settings


def save_settings() -> None:
    s = load_settings()
    with _settings_lock:
        tmp = settings_path().with_suffix(".tmp")
        tmp.write_text(json.dumps(s, ensure_ascii=False, indent=2), "utf-8")
        os.replace(tmp, settings_path())


def get_setting(key: str, default: Any = None) -> Any:
    return load_settings().get(key, default)


def set_setting(key: str, value: Any) -> None:
    load_settings()[key] = value
    save_settings()


def push_recent(key: str, paths: list[str], limit: int = 25) -> None:
    lst = [p for p in load_settings().get(key, []) if p not in paths]
    lst = [str(p) for p in paths] + lst
    set_setting(key, lst[:limit])


# ---------------------------------------------------------------- группы

@dataclass
class Group:
    num: int
    gid: str
    title: str
    emoji: str
    stage: int
    plan: str


GROUPS: list[Group] = [
    Group(1, "word", "Документы (Word)", "📝", 2, "Создание и правка .docx: шрифты, стили, таблицы, картинки, колонтитулы, оглавление, орфография, поиск и замена."),
    Group(2, "excel", "Таблицы (Excel)", "📊", 2, "Открытие и правка .xlsx и .csv: формулы, сортировка, фильтры, графики, сводные таблицы, объединение листов."),
    Group(3, "convert", "Конвертер", "🔄", 1, "Word, Excel, PowerPoint ↔ PDF, PDF → Word/Excel, картинки ↔ PDF, TXT, HTML, ODT, пачкой."),
    Group(4, "pdf", "PDF-инструменты", "📕", 1, "Объединить, разделить, повернуть, переставить, сжать, пароль, водяной знак, номера страниц, извлечь текст и картинки."),
    Group(5, "ocr", "Распознавание текста", "🔍", 3, "Скан или фото → Word или PDF с поиском, русский и английский."),
    Group(6, "images", "Картинки", "🖼", 3, "JPG, PNG, WEBP, HEIC: перевод, сжатие, размер, обрезка, удаление фона."),
    Group(7, "files", "Работа с файлами", "🗂", 4, "Массовое переименование, дубли, раскладка по папкам, ZIP/RAR/7z."),
    Group(8, "aitext", "Текст и ИИ", "🤖", 1, "Чат с ИИ по файлу: пересказ, перевод, исправление; дальше озвучка и расшифровка аудио."),
    Group(9, "templates", "Шаблоны", "📄", 2, "Резюме, договоры, счета, акты, письма, рассылка по шаблону из таблицы."),
    Group(10, "ux", "Удобство", "✨", 1, "Плитки, свои окна, перетаскивание, недавние файлы, тёмная тема, русский интерфейс."),
    Group(11, "slides", "Презентации", "📽", 2, "Создание и правка .pptx, слайды из Word или таблицы, экспорт в картинки и видео."),
    Group(12, "sign", "Подпись и печать", "✍", 3, "Подпись и печать в PDF и Word, подпись мышкой, дата и инициалы на каждой странице."),
    Group(13, "pdfedit", "Редактор PDF", "🖊", 3, "Правка текста в PDF, замена картинок, пометки, комментарии, зачернение данных."),
    Group(14, "compare", "Сравнение и проверка", "⚖", 4, "Разница между версиями Word, Excel, PDF, одинаковый текст, подсчёт слов."),
    Group(15, "data", "Данные плюс", "🧮", 4, "Чистка таблиц, объединение и разбивка Excel, CSV ↔ JSON ↔ XML, таблицы из PDF и сайтов."),
    Group(16, "media", "Медиа-конвертер", "🎬", 5, "Видео в MP4 и GIF, аудио в MP3 и WAV, звук из видео, сжатие, субтитры."),
    Group(17, "ebooks", "Электронные книги", "📚", 5, "EPUB, FB2, MOBI ↔ PDF и Word, чтение книг."),
    Group(18, "batch", "Пакетный режим", "⚙", 4, "Одно действие на всю папку, очередь задач, цепочки шагов."),
    Group(19, "security", "Безопасность файлов", "🔒", 4, "Шифрование паролем, удаление без восстановления, очистка скрытых данных."),
    Group(20, "search", "Поиск по компьютеру", "🔎", 4, "Поиск текста внутри Word, Excel, PDF и сканов, предпросмотр."),
    Group(21, "qr", "QR и штрихкоды", "▦", 3, "Создание и чтение, вставка в документы, этикетки."),
    Group(22, "print", "Печать и сканер", "🖨", 5, "Печать пачкой, буклеты, 2 или 4 страницы на лист, сканер в PDF."),
    Group(23, "cloud", "Облако и обмен", "☁", 5, "Google Drive, Яндекс Диск, отправка по почте."),
    Group(24, "proof", "Проверка текста", "✔", 5, "Орфография, канцелярит, читабельность, оформление по ГОСТ."),
    Group(25, "lang", "Языки", "🌐", 5, "Перевод документа с оформлением, транслитерация, языки интерфейса."),
    Group(26, "autofill", "Автозаполнение", "🧾", 2, "Справочник своих данных, которые сами подставляются в договоры и счета."),
    Group(27, "history", "История и откат", "↩", 4, "Версии файлов, отмена действий, своя корзина."),
    Group(28, "plugins", "Плагины", "🧩", 1, "Новые инструменты добавляются без переделки программы."),
]
GROUP_BY_ID = {g.gid: g for g in GROUPS}


# ---------------------------------------------------------------- реестр инструментов

@dataclass
class Param:
    key: str
    label: str
    kind: str = "text"  # text | int | float | choice | bool | pages | password | multiline
    default: Any = ""
    choices: list[str] = field(default_factory=list)
    help: str = ""


@dataclass
class Tool:
    tid: str
    group: str
    title: str
    desc: str
    run: Callable[["RunContext"], list[str]]
    params: list[Param] = field(default_factory=list)
    inputs: str = "*"         # фильтр расширений через пробел: ".pdf .docx" или "*"
    multi: bool = True
    needs_files: bool = True
    emoji: str = ""
    window: str = "standard"  # standard | chat | custom
    keywords: str = ""
    factory: Callable[..., Any] | None = None  # для своих окон (редакторы): factory(files, main) -> окно
    confirm: str = ""         # если не пусто — перед запуском спросить человека (необратимые действия)

    def accepts(self, path: str) -> bool:
        if self.inputs == "*":
            return True
        return Path(path).suffix.lower() in self.inputs.split()

    def schema_text(self) -> str:
        parts = []
        for p in self.params:
            s = f'"{p.key}" ({p.kind}) — {p.label}'
            if p.choices:
                s += f"; варианты: {p.choices}"
            if p.default not in ("", None):
                s += f"; по умолчанию: {p.default!r}"
            if p.help:
                s += f"; {p.help}"
            parts.append(s)
        return "\n".join(parts) or "(параметров нет)"


TOOLS: dict[str, Tool] = {}


def register_tool(tool: Tool) -> Tool:
    if not tool.emoji:
        g = GROUP_BY_ID.get(tool.group)
        tool.emoji = g.emoji if g else "🔧"
    TOOLS[tool.tid] = tool
    return tool


def tools_in_group(gid: str) -> list[Tool]:
    return [t for t in TOOLS.values() if t.group == gid]


class Cancelled(Exception):
    pass


class UserError(Exception):
    """Понятная пользователю ошибка (показывается без трассировки)."""


@dataclass
class RunContext:
    files: list[str]
    params: dict[str, Any]
    outdir: str | None = None
    log: Callable[[str], None] = print
    progress_cb: Callable[[int, int], None] = lambda a, b: None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    moves: list = field(default_factory=list)   # (откуда, куда) — для отката переименований и раскладки

    def p(self, key: str, default: Any = None) -> Any:
        v = self.params.get(key, default)
        return default if v is None else v

    def progress(self, i: int, n: int) -> None:
        if self.cancel_event.is_set():
            raise Cancelled()
        self.progress_cb(i, n)

    def out_dir_for(self, src: str | None) -> Path:
        if self.outdir:
            d = Path(self.outdir)
        elif src:
            d = Path(src).parent
        else:
            d = Path.home() / "Documents" / "Office Studio"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def out_path(self, src: str | None, suffix: str, ext: str, stem: str | None = None) -> Path:
        stem = stem or (Path(src).stem if src else "результат")
        return unique_path(self.out_dir_for(src) / f"{stem}{suffix}{ext}")


def unique_path(p: Path) -> Path:
    p = Path(p)
    if not p.exists():
        return p
    i = 2
    while True:
        cand = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not cand.exists():
            return cand
        i += 1


def default_params(tool: Tool) -> dict[str, Any]:
    return {p.key: p.default for p in tool.params}


def coerce_params(tool: Tool, raw: dict[str, Any]) -> dict[str, Any]:
    """Приводит значения (например от ИИ) к нужным типам."""
    out = default_params(tool)
    for p in tool.params:
        if p.key not in raw:
            continue
        v = raw[p.key]
        try:
            if p.kind == "int":
                v = int(float(v))
            elif p.kind == "float":
                v = float(v)
            elif p.kind == "bool":
                v = v if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "да", "yes", "on")
            elif p.kind == "choice":
                v = str(v)
                if p.choices and v not in p.choices:
                    low = {c.lower(): c for c in p.choices}
                    v = low.get(v.lower()) or next((c for c in p.choices if v.lower() in c.lower()), p.default)
            else:
                v = "" if v is None else str(v)
        except Exception:
            v = p.default
        out[p.key] = v
    return out


# ---------------------------------------------------------------- страницы

def parse_pages(spec: str, total: int) -> list[int]:
    """'1-3,5,8-' → индексы с нуля. Пусто или 'все' → все. Понимает 'чётные', 'нечётные', 'последняя'."""
    spec = (spec or "").strip().lower().replace(" ", "")
    if spec in ("", "все", "all", "*"):
        return list(range(total))
    if spec in ("чётные", "четные", "even"):
        return [i for i in range(total) if (i + 1) % 2 == 0]
    if spec in ("нечётные", "нечетные", "odd"):
        return [i for i in range(total) if (i + 1) % 2 == 1]
    res: list[int] = []
    for part in re.split(r"[,;]", spec):
        if not part:
            continue
        part = part.replace("последняя", str(total)).replace("last", str(total)).replace("—", "-").replace("–", "-")
        if "-" in part:
            a, b = part.split("-", 1)
            a_i = int(a) if a else 1
            b_i = int(b) if b else total
            step = 1 if b_i >= a_i else -1
            res.extend(range(a_i - 1, b_i - 1 + step, step))
        else:
            res.append(int(part) - 1)
    bad = [i + 1 for i in res if i < 0 or i >= total]
    if bad:
        raise UserError(f"В документе {total} стр., а указаны страницы: {bad}")
    return res


def find_font_file() -> str | None:
    cands = [
        r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    return None


def human_size(n: float) -> str:
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "Б" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} ТБ"
