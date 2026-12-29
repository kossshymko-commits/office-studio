"""Язык интерфейса. Русский — основной; английский переводит названия функций, разделов, кнопок и подписей."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QGroupBox, QLabel, QLineEdit, QTabWidget,
                               QWidget)

from .core import GROUPS, TOOLS, get_setting

LANGUAGES = {"Русский": "ru", "English": "en"}

EN = {
    # разделы
    "Документы (Word)": "Documents (Word)", "Таблицы (Excel)": "Spreadsheets (Excel)", "Конвертер": "Converter",
    "PDF-инструменты": "PDF tools", "Распознавание текста": "Text recognition (OCR)", "Картинки": "Images",
    "Работа с файлами": "File tools", "Текст и ИИ": "Text & AI", "Шаблоны": "Templates", "Удобство": "Comfort",
    "Презентации": "Presentations", "Подпись и печать": "Signature & stamp", "Редактор PDF": "PDF editor",
    "Сравнение и проверка": "Compare & check", "Данные плюс": "Data plus", "Медиа-конвертер": "Media converter",
    "Электронные книги": "E-books", "Пакетный режим": "Batch mode", "Безопасность файлов": "File security",
    "Поиск по компьютеру": "Search the computer", "QR и штрихкоды": "QR & barcodes", "Печать и сканер": "Print & scan",
    "Облако и обмен": "Cloud & sharing", "Проверка текста": "Proofreading", "Языки": "Languages",
    "Автозаполнение": "Autofill", "История и откат": "History & undo", "Плагины": "Plugins",
    # функции
    "Word, Excel, PowerPoint → PDF": "Word, Excel, PowerPoint → PDF", "PDF → Word": "PDF → Word",
    "PDF → Excel": "PDF → Excel", "Картинки → PDF": "Images → PDF", "PDF → картинки": "PDF → images",
    "Любой формат → любой": "Any format → any", "Текст из документа → TXT": "Document text → TXT",
    "TXT → Word": "TXT → Word", "Excel ↔ CSV": "Excel ↔ CSV", "Объединить PDF": "Merge PDF",
    "Разделить PDF": "Split PDF", "Повернуть страницы": "Rotate pages",
    "Удалить и переставить страницы": "Delete & reorder pages", "Сжать PDF": "Compress PDF",
    "Поставить пароль": "Add password", "Снять пароль": "Remove password", "Водяной знак": "Watermark",
    "Номера страниц": "Page numbers", "Вытащить картинки": "Extract images", "Вытащить текст": "Extract text",
    "Свойства PDF": "PDF properties", "ИИ: сделать с текстом": "AI: work with text", "Чат с ИИ по файлам": "Chat with AI about files",
    "Редактор документов": "Document editor", "Редактор таблиц": "Spreadsheet editor",
    "Редактор презентаций": "Presentation editor", "Шаблоны документов": "Document templates",
    "Мои данные (автозаполнение)": "My details (autofill)", "Рассылка по шаблону из таблицы": "Mail merge from a table",
    "Презентация из документа": "Presentation from a document", "Слайды из таблицы": "Slides from a table",
    "Слайды в картинки или видео": "Slides to images or video", "Распознать текст (скан → текст)": "Recognize text (scan → text)",
    "Картинки: другой формат": "Images: change format", "Сжать картинки": "Compress images",
    "Изменить размер": "Resize", "Обрезать картинки": "Crop images", "Повернуть или отразить": "Rotate or flip",
    "Удалить фон": "Remove background", "Создать QR-код или штрихкод": "Create QR code or barcode",
    "Прочитать QR и штрихкоды": "Read QR & barcodes", "Этикетки из таблицы": "Labels from a table",
    "Подпись, печать или дата на страницах": "Signature, stamp or date on pages",
    "Подпись или печать в Word": "Signature or stamp in Word", "Редактор PDF ": "PDF editor",
    "Массовое переименование": "Batch rename", "Найти дубли файлов": "Find duplicate files",
    "Разложить по папкам": "Sort into folders", "Упаковать в архив (ZIP, 7z)": "Pack into archive (ZIP, 7z)",
    "Распаковать архив (ZIP, RAR, 7z)": "Unpack archive (ZIP, RAR, 7z)", "Зашифровать паролем": "Encrypt with password",
    "Расшифровать": "Decrypt", "Удалить без восстановления": "Delete permanently",
    "Очистить скрытые данные": "Remove hidden data", "Поиск внутри файлов": "Search inside files",
    "Очередь задач": "Task queue", "Сравнить два документа": "Compare two documents",
    "Сравнить две таблицы": "Compare two spreadsheets", "Подсчёт слов и знаков": "Word & character count",
    "Найти одинаковый текст": "Find matching text", "Почистить таблицу": "Clean up a table",
    "Объединить таблицы": "Merge tables", "Разбить таблицу": "Split a table", "Таблицы с сайта в Excel": "Web tables to Excel",
    "Видео и аудио: другой формат": "Video & audio: change format", "Звук из видео": "Audio from video",
    "Сжать видео": "Compress video", "Обрезать видео или аудио": "Trim video or audio",
    "Расшифровать аудио и видео": "Transcribe audio & video", "Субтитры к видео": "Video subtitles",
    "Озвучить текст": "Text to speech", "Электронные книги: конвертер": "E-book converter", "Читалка книг": "Book reader",
    "2 или 4 страницы на листе": "2 or 4 pages per sheet", "Буклет (книжка)": "Booklet", "Печать пачкой": "Batch print",
    "Сканер в PDF": "Scan to PDF", "Сохранить в облако": "Save to cloud", "Проверка орфографии": "Spell check",
    "Канцелярит и «вода»": "Clichés & filler", "Оформление по ГОСТ": "GOST formatting",
    "Перевести документ": "Translate a document", "Транслитерация": "Transliteration",
    # кнопки и подписи
    "🖨 Печать": "🖨 Print", "📤 Отправить": "📤 Send", "📂 Открыть результат": "📂 Open result", "■ Стоп": "■ Stop",
    "Отправить": "Send", "Выбрать…": "Choose…", "📋 Вставить": "📋 Paste", "📂 Выбрать файлы": "📂 Choose files",
    "📁 Папку": "📁 Folder", "✕ Убрать": "✕ Remove", "Очистить": "Clear", "👁 Предпросмотр": "👁 Preview",
    "➕ В очередь": "➕ Queue", "▶  Запустить": "▶  Run", "▶ Запустить": "▶ Run", "✨ ИИ": "✨ AI", "Сделать": "Do it",
    "Настройки": "Settings", "Файлы": "Files", "Сохранять в:": "Save to:", "рядом с исходным файлом": "next to the original file",
    "Популярное": "Popular", "Все функции": "All functions", "Недавние результаты": "Recent results",
    "★ Избранное и мои цепочки": "★ Favorites & my chains", "📊 Статистика": "📊 Statistics", "⚙ Настройки": "⚙ Settings",
    "🔎 Поиск функции… Ctrl+K": "🔎 Find a function… Ctrl+K", "✨ Предлагаю:": "✨ Suggested:", "Отмена": "Cancel",
    "Сохранить": "Save", "Удалить": "Delete", "Готово": "Done", "Далее →": "Next →", "Пропустить": "Skip",
    "Начать работу": "Get started", "Позже": "Later", "⬇ Обновить": "⬇ Update", "Проверить ИИ": "Test AI",
    "Настройки": "Settings", "Проверять обновления": "Check for updates", "Работать в трее (Win+Shift+O)": "Run in tray (Win+Shift+O)",
    "🔎 Найти": "🔎 Search", "Похожие формы слов": "Similar word forms", "Во вложенных папках": "In subfolders",
    "Где:": "Where:", "📁 Показать в папке": "📁 Show in folder", "💾 Список в Excel": "💾 List to Excel",
    "▶ Выполнить очередь": "▶ Run queue", "■ Остановить": "■ Stop", "✕ Убрать выбранное": "✕ Remove selected",
    "🧹 Убрать выполненные": "🧹 Remove finished", "↩ Отменить выбранное действие": "↩ Undo selected action",
    "♻ Вернуть на место": "♻ Restore", "🗑 Очистить корзину": "🗑 Empty trash", "Действия": "Actions",
    "Корзина Office Studio": "Office Studio trash", "Версии файлов": "File versions", "📂 Открыть книгу": "📂 Open book",
    "🔄 В другой формат": "🔄 Convert", "🖨  Печать — выбрать принтер": "🖨  Print — choose printer",
    "📠 Сканировать страницу": "📠 Scan page", "💾 Сохранить PDF": "💾 Save PDF", "Копий:": "Copies:",
    "Сторон:": "Sides:", "На листе:": "Per sheet:", "Шрифт": "Font", "Настройки ИИ": "AI settings",
    "💾 Сохранить как кнопку": "💾 Save as a button", "📤 Отправить ответ": "📤 Send answer",
    "Перетащи файлы сюда мышкой. Порядок меняется перетаскиванием внутри списка.":
        "Drag files here. Reorder by dragging inside the list.",
}


def lang() -> str:
    return get_setting("ui_lang", "ru")


def tr(text: str) -> str:
    if lang() != "en" or not text:
        return text
    return EN.get(text, EN.get(text.strip(), text))


def apply_to_registry() -> None:
    """Названия функций и разделов — на выбранном языке (вызывается до построения окон)."""
    if lang() != "en":
        return
    for g in GROUPS:
        g.title = EN.get(g.title, g.title)
    for t in TOOLS.values():
        t.title = EN.get(t.title, t.title)


EN.update({
    "Поиск функции…        Ctrl+K": "Find a function…        Ctrl+K", "Команды": "Commands", "Настройки": "Settings",
    "Всё для документов. С ИИ.": "Everything for documents. With AI.",
    "Word, Excel, PDF, презентации и конвертер в одной программе. Напиши, что сделать, — остальное программа сделает сама.":
        "Word, Excel, PDF, presentations and a converter in one program. Type what you need, and the program does the rest.",
    "ИИ в каждом окне": "AI in every window", "Файлы не покидают компьютер": "Files never leave your computer",
    "Без интернета всё, кроме ИИ": "Everything works offline except cloud AI",
    "Что сделать? «эти сканы в один PDF, сожми и поставь пароль 2580» или «перескажи договор в 10 пунктов»":
        "What to do? “merge these scans into one PDF, compress it and set password 2580” or “summarize the contract in 10 points”",
    "ИИ не подключён: нажми ⚙ Настройки. Функции и так работают, а просьбы я всё равно попробую понять сам и открою нужное окно.":
        "Cloud AI is not set up: open ⚙ Settings. All functions still work, and I will try to understand requests myself.",
    "Перетащи файлы в любое место окна, выбери кнопкой или вставь Ctrl+V (можно скриншот и фото)":
        "Drop files anywhere in the window, choose them with the button or paste with Ctrl+V (screenshots and photos too)",
    "Нажми правой кнопкой на любую плитку → «В избранное». Цепочку из нескольких шагов ИИ можно сохранить кнопкой «Сохранить как кнопку».":
        "Right-click any tile → “Add to favorites”. A multi-step AI chain can be saved with “Save as button”.",
    "Все": "All", "ИИ:": "AI:", "Ключ API:": "API key:", "вставь ключ": "paste the key", "Модель:": "Model:",
    "Загрузить список": "Load list", "Адрес сервера:": "Server address:",
    "ИИ сразу запускает инструмент после настройки": "AI runs the tool right after setting it up",
    "Если облачный ИИ недоступен — сразу отвечает встроенный": "If cloud AI is unavailable, the built-in AI answers",
    "Тема оформления:": "Theme:", "Язык интерфейса:": "Interface language:", "Акцентный цвет:": "Accent color:",
    "Эффекты:": "Effects:", "3D-фон": "3D background", "Переходы": "Transitions", "Конфетти": "Confetti", "Звуки": "Sounds",
    "Перевод Word/Excel в PDF:": "Word/Excel to PDF engine:", "найдётся сам": "found automatically",
    "Папка для результатов:": "Output folder:", "Система:": "System:", "Проверить обновления": "Check for updates",
    "Показать тур": "Show the tour", "Папки-наблюдатели…": "Watched folders…",
    "Напиши, что сделать, например: «склей в один, страницы 1-3, поставь пароль 1234»":
        "Type what to do, e.g. “merge into one, pages 1-3, set password 1234”",
    "Склеить все результаты в один PDF:": "Merge all results into one PDF:",
})


def _lookup(t: str) -> str | None:
    """Перевод с сохранением значка в начале («📕 PDF-инструменты» → «📕 PDF tools»)."""
    t2 = t.strip()
    n = EN.get(t2)
    if n:
        return n
    i = 0
    while i < len(t2) and not t2[i].isalnum() and t2[i] not in "«(\"":
        i += 1
    if 0 < i < len(t2):
        n = EN.get(t2[i:].strip())
        if n:
            return t2[:i] + n
    if t2.startswith("Файлы  ("):
        return "Files  " + t2[len("Файлы  "):]
    if t2.startswith("Готово: ") and "скоро" in t2:
        return "Ready: " + t2.split(".")[0].split(": ")[1] + "."
    if t2.endswith("функций готово"):
        return t2.replace("функций готово", "functions ready")
    return None


def translate_widget(w: QWidget) -> None:
    for child in [w] + w.findChildren(QWidget):
        try:
            if isinstance(child, (QAbstractButton, QLabel)):
                n = _lookup(child.text())
                if n:
                    child.setText(n)
            elif isinstance(child, QGroupBox):
                n = _lookup(child.title())
                if n:
                    child.setTitle(n)
            elif isinstance(child, QLineEdit):
                n = _lookup(child.placeholderText())
                if n:
                    child.setPlaceholderText(n)
            elif isinstance(child, QTabWidget):
                for i in range(child.count()):
                    n = _lookup(child.tabText(i))
                    if n:
                        child.setTabText(i, n)
        except RuntimeError:
            pass


class _Hook(QObject):
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() and not obj.property("_i18n"):
            obj.setProperty("_i18n", True)
            translate_widget(obj)
        return False


_hook = None


def install(app: QApplication) -> None:
    """Английский интерфейс: каждое окно переводится при первом показе."""
    global _hook
    if lang() != "en" or _hook is not None:
        return
    _hook = _Hook(app)
    app.installEventFilter(_hook)
