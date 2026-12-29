"""Быстрый подбор инструмента по словам просьбы и типам файлов — без ИИ.

Нужен для трёх вещей:
1) ИИ на компьютере получает не весь список из десятков функций, а 10–12 самых подходящих — так он
   почти не ошибается и отвечает быстрее;
2) если ИИ вообще недоступен, программа всё равно открывает нужную функцию сама;
3) простые параметры (страницы, пароль, угол, формат) достаются прямо из текста.
"""
from __future__ import annotations

import re
from pathlib import Path

from .core import TOOLS, Tool

SYN = {
    "пдф": "pdf", "ворд": "word docx", "эксель": "excel xlsx", "ексель": "excel xlsx", "докс": "docx",
    "джпг": "jpg", "жпг": "jpg", "пнг": "png", "поверпоинт": "pptx презентац", "презентац": "pptx презентац слайд",
    "склей": "объедин склеи merge", "объедин": "объедин склеи", "соедин": "объедин склеи",
    "раздел": "раздел разбить split", "разбей": "раздел разбить", "разреж": "раздел разбить",
    "сожми": "сжать сжат уменьш", "сжать": "сжать сжат", "уменьш": "сжать уменьш размер",
    "пароль": "пароль защит", "запарол": "пароль защит", "сними": "снять убрать",
    "поверн": "повернуть поворот", "переверн": "повернуть", "водян": "водяной знак",
    "нумер": "номер нумерац", "скан": "распознать скан ocr", "распозна": "распознать ocr",
    "текст": "текст", "переведи": "перевести перевод", "перевед": "перевести перевод",
    "перескаж": "пересказ кратко", "кратко": "пересказ кратко", "резюме": "резюме шаблон",
    "договор": "договор шаблон", "счёт": "счёт шаблон", "счет": "счёт шаблон", "акт": "акт шаблон",
    "фон": "фон удалить", "qr": "qr код", "кьюар": "qr код", "штрих": "штрихкод barcode",
    "подпис": "подпись", "печат": "печать штамп", "этикет": "этикетки", "картин": "картинки изображ фото",
    "фото": "картинки фото изображ", "таблиц": "таблица excel", "письм": "письмо", "рассылк": "рассылка",
    "слайд": "слайд презентац", "видео": "видео mp4", "отредакт": "редактор", "редакт": "редактор",
    "закраш": "скрыть зачерн", "скрой": "скрыть зачерн", "зачерк": "скрыть зачерн",
    "переимен": "переименование имена", "назов": "переименование имена", "имена": "переименование имена",
    "дубл": "дубли одинаковые", "копии": "дубли одинаковые", "одинаков": "дубли одинаковый",
    "разлож": "разложить папкам порядок", "порядок": "разложить порядок", "рассорт": "разложить порядок",
    "архив": "архив zip упаковать", "заархив": "архив zip упаковать", "упаку": "архив упаковать", "зип": "zip архив",
    "распаку": "распаковать архив", "разархив": "распаковать архив", "rar": "распаковать rar", "рар": "распаковать rar",
    "зашифр": "зашифровать шифрование", "шифр": "зашифровать", "расшифр": "расшифровать",
    "удали навсегда": "удалить навсегда", "сотри": "удалить навсегда стереть", "уничтож": "удалить навсегда",
    "метадан": "метаданные скрытые", "exif": "метаданные exif", "gps": "метаданные gps",
    "сравн": "сравнить разница", "разниц": "сравнить разница", "отлич": "сравнить разница", "изменени": "сравнить изменения",
    "посчит": "подсчёт слов", "сколько слов": "подсчёт слов", "символ": "подсчёт символов знаков", "знак": "подсчёт знаков",
    "плагиат": "одинаковый текст совпадения", "уникальн": "одинаковый совпадения",
    "почист": "почистить таблицу", "очист": "почистить очистить", "json": "json данные", "xml": "xml данные",
    "csv": "csv данные", "сайт": "сайта страницы", "найди": "поиск найти", "поиск": "поиск найти", "где": "поиск найти",
    "отмен": "отменить откат история", "верни": "откат вернуть история", "версии": "версии история",
    "очеред": "очередь пакетно", "всю папку": "очередь пакетно папку",
    "обреж": "обрезать кадрировать", "кадрир": "обрезать кадрировать", "убер": "снять убрать удалить",
}
# общие глаголы почти ничего не говорят о функции: «поставь печать» — про печать, а не про «поставить пароль»
GENERIC = ("постав", "добав", "удали", "удалит", "убери", "убрат", "сделай", "сделат", "нужн", "хочу")

STOP = set("и в во на с со к ко по из за для от до у о об а но или же ли бы не это мне меня мой моя мои мою "
           "сделай сделать пожалуйста надо нужно хочу можно файл файлы файла документ документы этот эти этого "
           "все всё весь".split())


def _norm(word: str) -> str:
    w = word.lower().strip(".,!?;:«»\"'()")
    return w[:6] if len(w) > 6 else w


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-zа-яё0-9]+", text.lower()) if w not in STOP]


def _hay(t: Tool) -> str:
    from .core import GROUPS
    g = next((g for g in GROUPS if g.gid == t.group), None)
    return f"{t.title} {t.desc} {t.keywords} {g.title if g else ''}".lower()


def _exts(files: list[str]) -> set[str]:
    return {Path(f).suffix.lower() for f in files}


def accepts(t: Tool, files: list[str]) -> bool:
    if not files or t.inputs == "*":
        return True
    ins = set(t.inputs.split())
    return any(e in ins for e in _exts(files)) or any(Path(f).is_dir() for f in files)


def _idf(k6: str, hays: list[str]) -> float:
    """Редкое слово («метаданные») важнее частого («удалить», «файл»)."""
    import math
    df = sum(1 for h in hays if k6 in h)
    return min(2.0, 0.5 + math.log(len(hays) / max(1, df)) / 2)


def rank(text: str, files: list[str] | None = None, limit: int = 12) -> list[tuple[float, Tool]]:
    files = files or []
    words = _words(text)
    out = []
    hays = [_hay(t) for t in TOOLS.values()] or [""]
    for t in TOOLS.values():
        hay = _hay(t)
        title = t.title.lower()
        score = 0.0
        for wi, w in enumerate(words):
            keys = [w] + [v for k, vs in SYN.items() if w.startswith(k) for v in vs.split()]
            hit = 0.0
            for ki, k in enumerate(keys):
                k6 = _norm(k)
                if len(k6) < 2:
                    continue
                near = (1.0 if ki <= 1 else 0.8) * _idf(k6, hays)   # само слово и главный синоним важнее
                if k6 in title:
                    hit = max(hit, 3.0 * near)
                elif k6 in hay:
                    hit = max(hit, 1.5 * near)
            if w.startswith(GENERIC):
                hit *= 0.35
            score += hit
        if files:
            ok = accepts(t, files)
            score += (2.0 + (1.0 if t.inputs != "*" else 0.0)) if ok else -4.0
        # «из ворда в пдф»: формат источника и результата в названии
        if "pdf" in " ".join(words) and "pdf" in title:
            score += 0.5
        out.append((score, t))
    out.sort(key=lambda x: -x[0])
    return out[:limit]


def best(text: str, files: list[str] | None = None) -> tuple[float, Tool | None]:
    r = rank(text, files, 1)
    return (r[0][0], r[0][1]) if r and r[0][0] > 3.0 else (0.0, None)


def guess_params(t: Tool, text: str) -> dict:
    """Достаёт из текста то, что можно понять без ИИ: пароль, страницы, угол, формат, качество."""
    low = text.lower()
    keys = {p.key: p for p in t.params}
    out: dict = {}
    m = re.search(r"парол[ьемя]*\s*[:\-—]?\s*[«\"']?([^\s«»\"',;]+)", text, re.I)
    if m:
        # «поставь пароль» — новый пароль; «сними/открой/файл с паролем» — пароль от уже защищённого файла
        if "new_password" in keys:
            out["new_password"] = m.group(1)
        elif "password2" in keys:                       # «зашифруй паролем 1234»
            out["password"] = out["password2"] = m.group(1)
        elif "password" in keys and re.search(r"сним|убер|убра|откр|пароль от|с паролем|защищ|под паролем", low):
            out["password"] = m.group(1)
    m = re.search(r"(?:страниц[аыу]?|стр\.?)\s*([\d][\d\s,\-–]*)", low)
    if m and "pages" in keys:
        out["pages"] = m.group(1).replace("–", "-").replace(" ", "").strip(",")
    m = re.search(r"(90|180|270)\s*(?:°|град)", low)
    if m and "angle" in keys:
        out["angle"] = int(m.group(1))
    for k, p in keys.items():
        if p.kind == "choice" and p.choices:
            for c in p.choices:
                c_low = c.lower()
                if len(c_low) >= 3 and re.search(r"(?<![a-zа-яё])" + re.escape(c_low) + r"(?![a-zа-яё])", low):
                    out.setdefault(k, c)
    for k, v in strength_params(t, text).items():
        out.setdefault(k, v)
    if "text" in keys and t.group == "pdf":
        m = re.search(r"[«\"]([^»\"]{1,60})[»\"]", text)
        if m:
            out["text"] = m.group(1)
    return out


def strength_params(t: Tool, text: str) -> dict:
    """«Посильнее», «максимально» → самый сильный вариант; «чуть-чуть», «слегка» → самый мягкий.
    Это слова человека, поэтому они важнее выбора ИИ."""
    low = text.lower()
    out: dict = {}
    strong = re.search(r"посильн|сильн|максимал|по максимуму|макс\b|как можно меньше|очень сильно", low)
    soft = re.search(r"слегка|чуть|немного|немножко|легонько|без потери|не сильно", low)
    if not (strong or soft):
        return out
    for p in t.params:
        if p.kind != "choice":
            continue
        hi = [c for c in p.choices if re.search(r"сильн|максим|макс", c.lower())]
        lo = [c for c in p.choices if re.search(r"слаб|лёгк|легк|минимал|мягк", c.lower())]
        if strong and hi:
            out[p.key] = hi[0]
        elif soft and lo:
            out[p.key] = lo[0]
    return out


def shortlist_catalog(text: str, files: list[str], limit: int = 12) -> list[Tool]:
    """Инструменты для ИИ на компьютере: самые подходящие плюс «ИИ: сделать с текстом»."""
    tools = [t for _, t in rank(text, files, limit)]
    for must in ("ai_text", "word_editor", "sheet_editor"):
        t = TOOLS.get(must)
        if t and t not in tools:
            tools.append(t)
    return tools
