package ru.officestudio.core

/**
 * Полный список функций мобильной Office Studio — то же, что в версии для ПК,
 * без того, что на телефоне не имеет смысла (меню Проводника, трей, горячие клавиши, слежка за папками),
 * и с мобильными добавками (сканер камерой, QR камерой, «Поделиться»).
 */
object Catalog {
    val DOCS = setOf("docx", "odt", "rtf", "txt", "md", "html", "htm", "epub", "fb2")
    val SHEETS = setOf("xlsx", "ods", "csv", "tsv")
    val SLIDES = setOf("pptx", "odp")
    val PDF = setOf("pdf")
    val IMG = setOf("jpg", "jpeg", "png", "webp", "bmp", "gif", "heic", "heif")
    val AUDIO = setOf("mp3", "wav", "m4a", "aac", "ogg", "opus", "flac", "amr")
    val VIDEO = setOf("mp4", "mkv", "webm", "mov", "3gp", "avi")
    val ARCH = setOf("zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz")
    val OFFICE = DOCS + SHEETS + SLIDES
    val TEXTY = DOCS + SHEETS + SLIDES + PDF

    val LANGS = listOf("Английский", "Русский", "Белорусский", "Украинский", "Немецкий", "Французский", "Испанский", "Итальянский",
        "Польский", "Китайский", "Японский", "Корейский", "Турецкий", "Казахский", "Узбекский", "Арабский", "Португальский")
    private val LEVEL = Param("level", "Сила сжатия", PKind.CHOICE, "Среднее", listOf("Слабое", "Среднее", "Сильное"))

    val groups: List<GroupInfo> = listOf(
        GroupInfo("convert", "Конвертер", "🔄", 0xFF3B82F6.toInt(), "flip"),
        GroupInfo("pdf", "PDF-инструменты", "📕", 0xFFEF4444.toInt(), "pages"),
        GroupInfo("scan", "Сканер и распознавание", "📷", 0xFF06B6D4.toInt(), "scan"),
        GroupInfo("word", "Документы", "📝", 0xFF2563EB.toInt(), "type"),
        GroupInfo("excel", "Таблицы", "📊", 0xFF16A34A.toInt(), "bars"),
        GroupInfo("slides", "Презентации", "📽", 0xFFF97316.toInt(), "slides"),
        GroupInfo("aitext", "Текст и ИИ", "🤖", 0xFF8B5CF6.toInt(), "spark"),
        GroupInfo("templates", "Шаблоны и автозаполнение", "📄", 0xFF0EA5E9.toInt(), "stack"),
        GroupInfo("images", "Картинки", "🖼", 0xFFEC4899.toInt(), "zoom"),
        GroupInfo("qr", "QR и штрихкоды", "▦", 0xFF111827.toInt(), "qr"),
        GroupInfo("sign", "Подпись и печать", "✍", 0xFF7C3AED.toInt(), "pen"),
        GroupInfo("pdfedit", "Редактор PDF", "🖊", 0xFFDC2626.toInt(), "pen"),
        GroupInfo("files", "Файлы и архивы", "🗂", 0xFFCA8A04.toInt(), "box"),
        GroupInfo("compare", "Сравнение и проверка", "⚖", 0xFF0D9488.toInt(), "scale"),
        GroupInfo("data", "Данные", "🧮", 0xFF059669.toInt(), "grid"),
        GroupInfo("media", "Видео и звук", "🎬", 0xFFE11D48.toInt(), "wave"),
        GroupInfo("ebooks", "Электронные книги", "📚", 0xFF9333EA.toInt(), "book"),
        GroupInfo("print", "Печать", "🖨", 0xFF475569.toInt(), "print"),
        GroupInfo("security", "Безопасность", "🔒", 0xFF334155.toInt(), "lock"),
        GroupInfo("search", "Поиск в файлах", "🔎", 0xFF2563EB.toInt(), "zoom"),
        GroupInfo("cloud", "Облако и обмен", "☁", 0xFF0284C7.toInt(), "cloud"),
        GroupInfo("proof", "Проверка текста", "✔", 0xFF16A34A.toInt(), "check"),
        GroupInfo("lang", "Языки", "🌐", 0xFF0891B2.toInt(), "globe"),
        GroupInfo("history", "История и очередь", "↩", 0xFF64748B.toInt(), "clock"),
    )
    val groupMap: Map<String, GroupInfo> = groups.associateBy { it.id }

    private fun t(
        id: String, group: String, title: String, desc: String, emoji: String, inputs: Set<String> = emptySet(),
        params: List<Param> = emptyList(), keywords: String = "", needsFiles: Boolean = true, multi: Boolean = true,
        minFiles: Int = 1, screen: String? = null, confirm: String = "",
    ) = ToolInfo(id, group, title, desc, emoji, inputs, params, keywords, needsFiles, multi, minFiles, screen, confirm)

    val tools: List<ToolInfo> = listOf(
        // ── Конвертер
        t("office_to_pdf", "convert", "Документ → PDF", "Word, Excel, PowerPoint, ODT, RTF, TXT, книги — в PDF с оформлением", "📄",
            OFFICE, keywords = "перевести в pdf сохранить как pdf конвертировать word excel pptx docx xlsx"),
        t("pdf_to_word", "convert", "PDF → Word", "Текст и абзацы из PDF в редактируемый .docx; для сканов включается распознавание", "📝",
            PDF, listOf(Param("ocr", "Распознавать сканы", PKind.BOOL, "true")), "pdf в word docx ворд редактировать"),
        t("pdf_to_excel", "convert", "PDF → Excel", "Таблицы из PDF в .xlsx, каждая страница на свой лист", "📊",
            PDF, keywords = "pdf в excel xlsx таблица эксель"),
        t("images_to_pdf", "convert", "Картинки → PDF", "Фото и сканы в один PDF, по странице на картинку", "🖼",
            IMG, listOf(Param("page", "Размер страницы", PKind.CHOICE, "A4", listOf("A4", "По картинке", "Letter")),
                Param("fit", "Поля", PKind.CHOICE, "Небольшие", listOf("Без полей", "Небольшие", "Большие"))), "фото jpg png в pdf"),
        t("pdf_to_images", "convert", "PDF → картинки", "Каждая страница PDF — отдельная картинка PNG или JPG", "🖼",
            PDF, listOf(Param("format", "Формат", PKind.CHOICE, "PNG", listOf("PNG", "JPG")),
                Param("dpi", "Чёткость", PKind.CHOICE, "150 dpi", listOf("96 dpi", "150 dpi", "200 dpi", "300 dpi"))), "pdf в jpg png картинки фото"),
        t("office_any", "convert", "Любой формат → любой", "DOCX, ODT, RTF, TXT, HTML, MD, EPUB, FB2, XLSX, ODS, CSV, PPTX — в нужный формат", "🔁",
            OFFICE + PDF, listOf(Param("format", "Во что", PKind.CHOICE, "DOCX", listOf("DOCX", "PDF", "ODT", "RTF", "TXT", "HTML", "MD", "EPUB", "FB2", "XLSX", "ODS", "CSV", "PPTX"))),
            "перевести формат конвертировать odt rtf html"),
        t("to_txt", "convert", "Текст из документа → TXT", "Весь текст файла в простой .txt", "📃", TEXTY, keywords = "текст txt вытащить"),
        t("txt_to_word", "convert", "TXT → Word", "Текст в оформленный .docx: заголовки, списки, таблицы Markdown", "📝",
            setOf("txt", "md"), listOf(Param("font", "Шрифт", PKind.CHOICE, "Times New Roman", listOf("Times New Roman", "Arial", "Calibri")),
                Param("size", "Размер", PKind.CHOICE, "14", listOf("12", "13", "14"))), "txt в word docx"),
        t("excel_csv", "convert", "Excel ↔ CSV", "XLSX в CSV (по листу) и CSV в XLSX", "📊", setOf("xlsx", "ods", "csv", "tsv"), keywords = "csv excel xlsx"),

        // ── PDF
        t("pdf_merge", "pdf", "Объединить PDF", "Склеить несколько PDF в один в нужном порядке", "➕", PDF + IMG, minFiles = 2,
            keywords = "склеить объединить соединить merge несколько pdf"),
        t("pdf_split", "pdf", "Разделить PDF", "По страницам, по диапазонам или по N страниц", "✂",
            PDF, listOf(Param("mode", "Как делить", PKind.CHOICE, "Каждая страница", listOf("Каждая страница", "По диапазонам", "По N страниц")),
                Param("pages", "Диапазоны или N", PKind.TEXT, "", hint = "например 1-3,4-10 или 5")), "разделить разбить split"),
        t("pdf_rotate", "pdf", "Повернуть страницы", "Повернуть все или выбранные страницы", "🔃",
            PDF, listOf(Param("angle", "Угол", PKind.CHOICE, "90", listOf("90", "180", "270")),
                Param("pages", "Страницы", PKind.TEXT, "", hint = "пусто — все; например 1,3-5")), "повернуть поворот"),
        t("pdf_pages", "pdf", "Удалить и переставить страницы", "Оставить нужные страницы в нужном порядке", "📑",
            PDF, listOf(Param("order", "Порядок страниц", PKind.TEXT, "", hint = "например 3,1,2,5-7; пусто — откроется выбор"),
                Param("delete", "Удалить страницы", PKind.TEXT, "", hint = "например 2,4")), "удалить страницу переставить порядок", multi = false),
        t("pdf_compress", "pdf", "Сжать PDF", "Уменьшить размер: пережатие картинок внутри", "🗜", PDF, listOf(LEVEL), "сжать уменьшить размер"),
        t("pdf_protect", "pdf", "Поставить пароль на PDF", "Шифрование AES-256, запрет печати и копирования по желанию", "🔐",
            PDF, listOf(Param("password", "Пароль", PKind.PASSWORD), Param("noprint", "Запретить печать", PKind.BOOL, "false"),
                Param("nocopy", "Запретить копирование", PKind.BOOL, "false")), "пароль защитить запаролить"),
        t("pdf_unprotect", "pdf", "Снять пароль с PDF", "Убрать пароль, если вы его знаете", "🔓",
            PDF, listOf(Param("password", "Пароль", PKind.PASSWORD)), "снять пароль убрать защиту"),
        t("pdf_watermark", "pdf", "Водяной знак", "Текст наискосок по каждой странице", "💧",
            PDF, listOf(Param("text", "Текст", PKind.TEXT, "КОПИЯ"), Param("opacity", "Прозрачность", PKind.CHOICE, "20%", listOf("10%", "20%", "35%", "50%")),
                Param("color", "Цвет", PKind.COLOR, "#808080")), "водяной знак копия образец"),
        t("pdf_numbers", "pdf", "Номера страниц", "Номера внизу или вверху, формат «1» или «Стр. 1 из 10»", "🔢",
            PDF, listOf(Param("pos", "Где", PKind.CHOICE, "Внизу по центру", listOf("Внизу по центру", "Внизу справа", "Вверху справа")),
                Param("style", "Вид", PKind.CHOICE, "1", listOf("1", "Стр. 1", "1 из 10", "Стр. 1 из 10")), Param("start", "Начать с", PKind.NUMBER, "1")),
            "номера страниц пронумеровать нумерация"),
        t("pdf_extract_images", "pdf", "Вытащить картинки из PDF", "Все картинки внутри PDF — отдельными файлами", "🖼", PDF, keywords = "извлечь картинки фото из pdf"),
        t("pdf_extract_text", "pdf", "Вытащить текст из PDF", "Весь текст в TXT или DOCX", "📃",
            PDF, listOf(Param("format", "Формат", PKind.CHOICE, "TXT", listOf("TXT", "DOCX"))), "извлечь текст из pdf"),
        t("pdf_info", "pdf", "Свойства PDF", "Страницы, размер, автор, шифрование, шрифты, картинки", "ℹ", PDF, keywords = "свойства информация о pdf"),

        // ── Сканер и OCR
        t("scanner", "scan", "Сканер документов", "Камера → поиск краёв → выравнивание → чёткость → PDF или картинки", "📷",
            needsFiles = false, screen = "scanner", keywords = "сканер сканировать камера фото документа скан"),
        t("ocr", "scan", "Распознать текст", "Скан, фото или PDF без текста → Word, TXT или PDF с поиском", "🔍",
            IMG + PDF, listOf(Param("lang", "Язык", PKind.CHOICE, "Русский + английский", listOf("Русский + английский", "Русский", "Английский")),
                Param("format", "Результат", PKind.CHOICE, "DOCX", listOf("DOCX", "TXT", "PDF с поиском"))), "распознать текст ocr скан фото"),
        t("qr_scan", "scan", "Сканировать QR камерой", "Наведите камеру на QR-код или штрихкод", "▦", needsFiles = false, screen = "qrscan",
            keywords = "qr камера прочитать сканировать штрихкод"),

        // ── Документы
        t("word_editor", "word", "Редактор документов", "Открыть и править DOCX, ODT, RTF, TXT: стили, списки, таблицы, картинки", "📝",
            DOCS, screen = "doc", multi = false, needsFiles = false, keywords = "редактор word docx написать документ открыть править"),
        t("find_replace", "word", "Найти и заменить", "Замена слов сразу во многих документах и таблицах", "🔁",
            DOCS + SHEETS + SLIDES, listOf(Param("find", "Найти", PKind.TEXT), Param("replace", "Заменить на", PKind.TEXT),
                Param("case", "Учитывать регистр", PKind.BOOL, "false")), "найти заменить замена"),
        t("doc_toc", "word", "Оглавление и нумерация", "Вставить оглавление по заголовкам и номера страниц в DOCX", "📑",
            setOf("docx", "odt", "rtf", "txt", "md"), listOf(Param("numbers", "Номера страниц", PKind.BOOL, "true")), "оглавление содержание номера страниц"),
        t("doc_format", "word", "Оформить документ", "Шрифт, размер, интервал, отступ, поля — для всего документа", "🅰",
            setOf("docx", "odt", "rtf", "txt", "md"), listOf(Param("font", "Шрифт", PKind.CHOICE, "Times New Roman", listOf("Times New Roman", "Arial", "Calibri", "Georgia")),
                Param("size", "Размер", PKind.CHOICE, "14", listOf("11", "12", "13", "14", "16")),
                Param("spacing", "Интервал", PKind.CHOICE, "1,5", listOf("1", "1,15", "1,5", "2")),
                Param("indent", "Отступ первой строки, см", PKind.CHOICE, "1,25", listOf("0", "1", "1,25", "1,5")),
                Param("align", "Выравнивание", PKind.CHOICE, "По ширине", listOf("По ширине", "Слева"))), "шрифт оформить интервал отступ"),

        // ── Таблицы
        t("sheet_editor", "excel", "Редактор таблиц", "XLSX, ODS, CSV: формулы на русском, сортировка, фильтр, график", "📊",
            SHEETS, screen = "sheet", multi = false, needsFiles = false, keywords = "редактор excel таблица формулы открыть"),
        t("sheet_sort", "excel", "Сортировка и фильтр", "Отсортировать строки по столбцу и оставить нужные", "↕",
            SHEETS, listOf(Param("column", "Столбец (буква или название)", PKind.TEXT, "A"), Param("desc", "По убыванию", PKind.BOOL, "false"),
                Param("filter", "Оставить строки, где есть", PKind.TEXT, "")), "сортировать отсортировать фильтр"),
        t("sheet_chart", "excel", "График из таблицы", "Столбцы, линия или круг по данным таблицы — картинка PNG", "📈",
            SHEETS, listOf(Param("kind", "Вид", PKind.CHOICE, "Столбцы", listOf("Столбцы", "Линия", "Круг"))), "график диаграмма chart"),
        t("sheet_pivot", "excel", "Сводная таблица", "Суммы и количество по группам", "🧮",
            SHEETS, listOf(Param("by", "Группировать по столбцу", PKind.TEXT, "A"), Param("value", "Считать столбец", PKind.TEXT, "B"),
                Param("fn", "Что считать", PKind.CHOICE, "Сумма", listOf("Сумма", "Количество", "Среднее", "Максимум", "Минимум"))), "сводная итоги группировать"),

        // ── Презентации
        t("slides_editor", "slides", "Редактор презентаций", "Слайды PPTX: заголовки, пункты, картинки, темы оформления", "📽",
            SLIDES, screen = "deck", multi = false, needsFiles = false, keywords = "презентация слайды редактор pptx"),
        t("slides_from_doc", "slides", "Презентация из документа", "Заголовки — слайды, абзацы — пункты; ИИ сократит текст", "🪄",
            DOCS + PDF, listOf(Param("theme", "Оформление", PKind.CHOICE, "Океан", Deck.THEMES.map { it.name }),
                Param("ai", "Сократить текст ИИ", PKind.BOOL, "true")), "презентация из документа слайды из текста"),
        t("slides_from_table", "slides", "Слайды из таблицы", "Каждая строка таблицы — слайд", "🗂",
            SHEETS, listOf(Param("theme", "Оформление", PKind.CHOICE, "Океан", Deck.THEMES.map { it.name })),
            "слайды из таблицы каждая строка"),
        t("slides_export", "slides", "Слайды в картинки, PDF или видео", "Каждый слайд — PNG, весь набор — PDF или MP4 с переходами", "🎞",
            SLIDES, listOf(Param("format", "Во что", PKind.CHOICE, "PNG", listOf("PNG", "PDF", "MP4")),
                Param("sec", "Секунд на слайд (видео)", PKind.NUMBER, "4")), "слайды в картинки видео"),

        // ── ИИ
        t("ai_text", "aitext", "ИИ: сделать с текстом", "Пересказ, перевод, исправление, ответ на письмо, план, вопросы по файлу", "✨",
            TEXTY + IMG, listOf(Param("task", "Что сделать", PKind.CHOICE, "Кратко пересказать",
                listOf("Кратко пересказать", "Исправить ошибки", "Переписать проще", "Сделать официальнее", "Ответить на письмо", "Составить план", "Главные мысли списком", "Своя просьба")),
                Param("prompt", "Своя просьба", PKind.MULTILINE, "", hint = "например: выпиши все даты и суммы")),
            "ии пересказ кратко суть исправь перепиши", needsFiles = false),
        t("ai_chat", "aitext", "Чат с ИИ", "Вопросы и ответы; можно приложить файлы", "💬", TEXTY, screen = "chat", needsFiles = false,
            keywords = "чат ии спросить вопрос нейросеть"),
        t("ai_write", "aitext", "ИИ: написать документ", "Письмо, заявление, объявление, статья — по описанию, сразу в DOCX", "🖋",
            needsFiles = false, params = listOf(Param("prompt", "Что написать", PKind.MULTILINE, "", hint = "например: объяснительная об опоздании из-за пробки"),
                Param("format", "Файл", PKind.CHOICE, "DOCX", listOf("DOCX", "PDF", "TXT"))), keywords = "написать составить сочинить текст письмо"),
        t("audio_transcribe", "aitext", "Расшифровать аудио и видео", "Речь в текст без интернета (русский); результат TXT, DOCX и SRT", "🎙",
            AUDIO + VIDEO, listOf(Param("format", "Результат", PKind.CHOICE, "DOCX", listOf("DOCX", "TXT", "SRT"))), "расшифровать аудио диктофон голос в текст"),
        t("tts", "aitext", "Озвучить текст", "Голос телефона читает документ; файл WAV", "🔊",
            TEXTY, listOf(Param("lang", "Язык", PKind.CHOICE, "Русский", listOf("Русский", "Английский")),
                Param("rate", "Скорость", PKind.CHOICE, "Обычная", listOf("Медленная", "Обычная", "Быстрая"))), "озвучить прочитать вслух голос", needsFiles = false),

        // ── Шаблоны
        t("templates", "templates", "Шаблоны документов", "Резюме, договоры, счета, акты, письма, заявления — заполнить и сохранить", "📄",
            needsFiles = false, screen = "templates", keywords = "шаблон резюме договор счёт акт заявление доверенность"),
        t("autofill", "templates", "Мои данные", "ФИО, компания, реквизиты — сами подставляются в шаблоны", "🧾",
            needsFiles = false, screen = "profile", keywords = "мои данные реквизиты автозаполнение профиль"),
        t("mail_merge", "templates", "Рассылка по шаблону", "Документ с полями {Имя} + таблица → по документу на каждую строку", "✉",
            DOCS + SHEETS, minFiles = 2, params = listOf(Param("format", "Результат", PKind.CHOICE, "DOCX", listOf("DOCX", "PDF")),
                Param("name", "Имена файлов по столбцу", PKind.TEXT, "", hint = "например ФИО")), keywords = "рассылка слияние по шаблону"),

        // ── Картинки
        t("img_convert", "images", "Картинки: другой формат", "JPG, PNG, WEBP, HEIC ↔ друг в друга", "🔄",
            IMG, listOf(Param("format", "Во что", PKind.CHOICE, "JPG", listOf("JPG", "PNG", "WEBP"))), "heic jpg png webp формат картинки"),
        t("img_compress", "images", "Сжать картинки", "Меньше вес без видимой потери", "🗜",
            IMG, listOf(LEVEL, Param("maxside", "Длинная сторона не больше", PKind.CHOICE, "2560", listOf("1280", "1920", "2560", "Как есть"))), "сжать фото уменьшить вес"),
        t("img_resize", "images", "Изменить размер", "По ширине, высоте или в процентах", "📐",
            IMG, listOf(Param("width", "Ширина, пкс", PKind.NUMBER, "1280"), Param("height", "Высота, пкс (0 — по пропорции)", PKind.NUMBER, "0"),
                Param("percent", "Или проценты (0 — не использовать)", PKind.NUMBER, "0")), "размер уменьшить увеличить разрешение"),
        t("img_crop", "images", "Обрезать картинки", "Квадрат, 16:9, 4:3, 3:4, 9:16 или поля", "✂",
            IMG, listOf(Param("ratio", "Пропорция", PKind.CHOICE, "1:1", listOf("1:1", "4:3", "3:4", "16:9", "9:16", "Убрать поля")),), "обрезать кадрировать квадрат"),
        t("img_rotate", "images", "Повернуть или отразить", "Поворот на 90/180/270 и зеркало", "🔃",
            IMG, listOf(Param("angle", "Поворот", PKind.CHOICE, "90", listOf("0", "90", "180", "270")),
                Param("mirror", "Отражение", PKind.CHOICE, "Нет", listOf("Нет", "По горизонтали", "По вертикали"))), "повернуть отразить зеркало"),
        t("img_bg_remove", "images", "Удалить фон", "Вырезать человека или предмет — PNG с прозрачным фоном", "🪄",
            IMG, listOf(Param("bg", "Новый фон", PKind.CHOICE, "Прозрачный", listOf("Прозрачный", "Белый", "Чёрный", "Размытый"))), "удалить фон вырезать"),
        t("img_collage", "images", "Коллаж и лист фото", "Несколько фото на одном листе A4 или в сетке", "🧩",
            IMG, listOf(Param("cols", "Колонок", PKind.CHOICE, "2", listOf("1", "2", "3", "4")), Param("format", "Результат", PKind.CHOICE, "PDF", listOf("PDF", "JPG"))),
            "коллаж несколько фото на листе", minFiles = 2),

        // ── QR
        t("qr_make", "qr", "Создать QR-код или штрихкод", "Ссылка, текст, Wi-Fi, контакт; EAN-13, Code 128", "▦",
            needsFiles = false, params = listOf(Param("kind", "Вид", PKind.CHOICE, "QR: ссылка или текст",
                listOf("QR: ссылка или текст", "QR: Wi-Fi", "QR: контакт", "Штрихкод Code 128", "Штрихкод EAN-13")),
                Param("text", "Текст, ссылка или цифры", PKind.MULTILINE, ""), Param("ssid", "Сеть Wi-Fi (для Wi-Fi)", PKind.TEXT, ""),
                Param("wifipass", "Пароль Wi-Fi (для Wi-Fi)", PKind.TEXT, ""), Param("size", "Размер, пкс", PKind.NUMBER, "1024")), keywords = "создать сделать qr код штрихкод сгенерировать ссылка на сайт wifi визитка"),
        t("qr_read", "qr", "Прочитать QR и штрихкоды", "С картинки или страниц PDF", "🔎", IMG + PDF, keywords = "прочитать распознать qr штрихкод"),
        t("labels", "qr", "Этикетки из таблицы", "Наклейки с текстом и QR/штрихкодом по строкам таблицы — PDF для печати", "🏷",
            SHEETS, listOf(Param("code", "Код", PKind.CHOICE, "QR", listOf("QR", "Штрихкод Code 128", "Без кода")),
                Param("codecol", "Столбец для кода", PKind.TEXT, "A"), Param("grid", "Этикеток на листе", PKind.CHOICE, "3×8", listOf("2×5", "3×7", "3×8", "4×10"))), "этикетки наклейки ценники"),

        // ── Подпись
        t("stamp_pages", "sign", "Подпись, печать или дата на страницах", "Ваша подпись, печать, инициалы или дата — на нужные страницы PDF", "✍",
            PDF, listOf(Param("what", "Что поставить", PKind.CHOICE, "Подпись", listOf("Подпись", "Печать", "Дата", "Инициалы", "Текст")),
                Param("text", "Текст (для «Текст» и «Инициалы»)", PKind.TEXT, ""), Param("pages", "Страницы", PKind.CHOICE, "Последняя", listOf("Последняя", "Все", "Первая")),
                Param("pos", "Где", PKind.CHOICE, "Внизу справа", listOf("Внизу справа", "Внизу слева", "Внизу по центру", "Вверху справа"))), "подпись печать штамп дата подписать"),
        t("sign_word", "sign", "Подпись или печать в Word", "Вставить подпись или печать в конец DOCX", "🖋",
            setOf("docx"), listOf(Param("what", "Что", PKind.CHOICE, "Подпись", listOf("Подпись", "Печать"))), "подпись в word docx"),
        t("sign_draw", "sign", "Моя подпись и печать", "Нарисовать подпись пальцем или загрузить фото печати", "🖊",
            needsFiles = false, screen = "signpad", keywords = "нарисовать подпись пальцем печать загрузить"),

        // ── Редактор PDF
        t("pdf_editor", "pdfedit", "Редактор PDF", "Текст поверх, пометки, выделение, зачернение, заметки на страницах", "🖊",
            PDF, screen = "pdfedit", multi = false, keywords = "редактировать pdf пометки выделить зачеркнуть"),
        t("pdf_redact", "pdfedit", "Зачернить данные", "Найти и закрасить телефоны, почту, номера карт или свои слова", "⬛",
            PDF, listOf(Param("what", "Что закрасить", PKind.CHOICE, "Телефоны и почту", listOf("Телефоны и почту", "Номера карт и счетов", "Свои слова")),
                Param("words", "Свои слова через запятую", PKind.TEXT, "")), "зачернить скрыть данные закрасить"),
        t("pdf_fill", "pdfedit", "Заполнить форму PDF", "Поля формы PDF по вашим данным", "🧾", PDF, screen = "pdfform", multi = false, keywords = "заполнить форму поля pdf"),

        // ── Файлы
        t("archive_make", "files", "Упаковать в архив", "ZIP (с паролем по желанию), 7z, TAR.GZ", "📦",
            params = listOf(Param("format", "Формат", PKind.CHOICE, "ZIP", listOf("ZIP", "7Z", "TAR.GZ")), Param("password", "Пароль (только ZIP)", PKind.PASSWORD, ""),
                Param("name", "Имя архива", PKind.TEXT, "Архив")), keywords = "архив zip упаковать заархивировать"),
        t("archive_extract", "files", "Распаковать архив", "ZIP, RAR, 7z, TAR, GZ — в том числе с паролем", "📂",
            ARCH, listOf(Param("password", "Пароль (если есть)", PKind.PASSWORD, "")), "распаковать разархивировать rar zip 7z"),
        t("files_rename", "files", "Массовое переименование", "Шаблон имени с номером и датой, замена слов, регистр", "🏷",
            params = listOf(Param("pattern", "Шаблон", PKind.TEXT, "{имя}", hint = "{имя} {n} {дата} {расш}"),
                Param("find", "Заменить в имени", PKind.TEXT, ""), Param("replace", "На", PKind.TEXT, ""),
                Param("case", "Регистр", PKind.CHOICE, "Как есть", listOf("Как есть", "строчные", "ПРОПИСНЫЕ")), Param("start", "Номер с", PKind.NUMBER, "1")),
            keywords = "переименовать имена файлов", minFiles = 1),
        t("files_dupes", "files", "Найти дубли", "Одинаковые файлы среди выбранных — по содержимому", "👯", keywords = "дубли копии одинаковые файлы", minFiles = 2),
        t("files_sort", "files", "Разложить по папкам", "По типу, дате или расширению — в архив с папками", "🗃",
            params = listOf(Param("by", "По чему", PKind.CHOICE, "По типу", listOf("По типу", "По месяцу", "По расширению"))), keywords = "разложить по папкам рассортировать"),

        // ── Сравнение
        t("compare_docs", "compare", "Сравнить два документа", "Что добавили и что удалили — подсветка и отчёт", "⚖",
            TEXTY, minFiles = 2, multi = true, keywords = "сравнить разница отличия версии документ"),
        t("compare_sheets", "compare", "Сравнить две таблицы", "Изменённые ячейки, новые и удалённые строки", "📊", SHEETS, minFiles = 2, keywords = "сравнить таблицы excel разница"),
        t("text_stats", "compare", "Подсчёт слов и знаков", "Слова, знаки с пробелами и без, абзацы, страницы, время чтения", "🔢", TEXTY, keywords = "подсчёт слов знаков символов"),
        t("text_similarity", "compare", "Найти одинаковый текст", "Процент совпадения и общие фрагменты в документах", "🧬", TEXTY, minFiles = 2, keywords = "одинаковый текст совпадения плагиат"),

        // ── Данные
        t("data_clean", "data", "Почистить таблицу", "Пробелы, пустые строки, дубли, числа-текстом, даты", "🧹",
            SHEETS, listOf(Param("dupes", "Убрать дубли строк", PKind.BOOL, "true"), Param("empty", "Убрать пустые строки", PKind.BOOL, "true"),
                Param("trim", "Убрать лишние пробелы", PKind.BOOL, "true"), Param("numbers", "Числа-текст в числа", PKind.BOOL, "true")), "почистить таблицу дубли пробелы"),
        t("data_merge", "data", "Объединить таблицы", "Много XLSX/CSV в одну, по заголовкам", "🔗", SHEETS, minFiles = 2,
            params = listOf(Param("source", "Добавить столбец «Источник»", PKind.BOOL, "true")), keywords = "объединить таблицы склеить excel"),
        t("data_split", "data", "Разбить таблицу", "По значению столбца или по N строк", "✂",
            SHEETS, listOf(Param("mode", "Как", PKind.CHOICE, "По столбцу", listOf("По столбцу", "По N строк")),
                Param("value", "Столбец или N", PKind.TEXT, "A")), "разбить таблицу разделить"),
        t("data_convert", "data", "CSV ↔ JSON ↔ XML ↔ Excel", "Перевод данных между форматами", "🔀",
            SHEETS + setOf("json", "xml"), listOf(Param("format", "Во что", PKind.CHOICE, "XLSX", listOf("XLSX", "CSV", "JSON", "XML"))), "json xml csv данные"),
        t("web_tables", "data", "Таблицы с сайта", "Ссылка на страницу → все таблицы в Excel", "🌐",
            needsFiles = false, params = listOf(Param("url", "Адрес страницы", PKind.TEXT, "", hint = "https://...")), keywords = "таблица с сайта страницы"),

        // ── Медиа
        t("media_convert", "media", "Видео и аудио: другой формат", "Видео в MP4, звук в M4A или WAV", "🎬",
            AUDIO + VIDEO, listOf(Param("format", "Во что", PKind.CHOICE, "MP4", listOf("MP4", "M4A", "WAV"))), "видео mp4 формат конвертировать"),
        t("media_audio", "media", "Звук из видео", "Дорожка звука отдельным файлом M4A или WAV", "🎵",
            VIDEO, listOf(Param("format", "Формат", PKind.CHOICE, "M4A", listOf("M4A", "WAV"))), "звук из видео музыка вытащить аудио mp3"),
        t("media_compress", "media", "Сжать видео", "Меньше вес для мессенджеров", "🗜",
            VIDEO, listOf(Param("res", "Размер", PKind.CHOICE, "720p", listOf("480p", "720p", "1080p")), LEVEL), "сжать видео уменьшить"),
        t("media_trim", "media", "Обрезать видео или аудио", "Оставить кусок от и до", "✂",
            AUDIO + VIDEO, listOf(Param("from", "С (мм:сс)", PKind.TEXT, "00:00"), Param("to", "До (мм:сс)", PKind.TEXT, "00:30")), "обрезать видео кусок"),
        t("media_gif", "media", "Видео в GIF", "Короткий кусок видео — анимированная GIF", "🎞",
            VIDEO, listOf(Param("from", "С (мм:сс)", PKind.TEXT, "00:00"), Param("sec", "Длина, сек", PKind.NUMBER, "5"),
                Param("width", "Ширина", PKind.CHOICE, "480", listOf("320", "480", "640"))), "gif гифка анимация"),
        t("media_subtitles", "media", "Субтитры к видео", "Распознать речь и сохранить SRT", "💬", AUDIO + VIDEO, keywords = "субтитры srt"),

        // ── Книги
        t("ebook_convert", "ebooks", "Электронные книги: конвертер", "EPUB, FB2, DOCX, PDF, TXT — друг в друга", "📚",
            DOCS + PDF, listOf(Param("format", "Во что", PKind.CHOICE, "EPUB", listOf("EPUB", "FB2", "PDF", "DOCX", "TXT"))), "книга epub fb2 конвертер"),
        t("ebook_reader", "ebooks", "Читалка книг", "EPUB, FB2, TXT, DOCX, PDF: шрифт, тема, закладки, чтение вслух", "📖",
            DOCS + PDF, screen = "reader", multi = false, keywords = "читать книгу читалка"),

        // ── Печать
        t("print_file", "print", "Печать", "Печать на принтер телефона или в PDF: страницы, копии, двусторонняя", "🖨",
            OFFICE + PDF + IMG, keywords = "печать распечатать принтер"),
        t("print_nup", "print", "2 или 4 страницы на листе", "Уменьшить и разместить несколько страниц на листе A4", "🗐",
            PDF + OFFICE, listOf(Param("n", "Страниц на листе", PKind.CHOICE, "2", listOf("2", "4", "6", "9"))), "несколько страниц на листе"),
        t("print_booklet", "print", "Буклет (книжка)", "Страницы в порядке для печати книжкой и сгиба пополам", "📖", PDF + OFFICE, keywords = "буклет книжка брошюра"),

        // ── Безопасность
        t("file_encrypt", "security", "Зашифровать паролем", "AES-256: без пароля файл не открыть", "🔐",
            params = listOf(Param("password", "Пароль", PKind.PASSWORD), Param("password2", "Ещё раз", PKind.PASSWORD)), keywords = "зашифровать шифрование пароль"),
        t("file_decrypt", "security", "Расшифровать", "Вернуть файл .osenc в исходный вид", "🔓", setOf("osenc"),
            listOf(Param("password", "Пароль", PKind.PASSWORD)), "расшифровать"),
        t("meta_clean", "security", "Очистить скрытые данные", "GPS и камера в фото, автор и правки в документах и PDF", "🧽",
            IMG + OFFICE + PDF, keywords = "метаданные exif gps автор скрытые данные"),
        t("file_shred", "security", "Удалить без восстановления", "Перезаписать рабочие копии и очистить историю Office Studio", "🗑",
            needsFiles = false, confirm = "Все рабочие копии и результаты в Office Studio будут стёрты без возможности вернуть. Продолжить?",
            keywords = "удалить навсегда стереть"),

        // ── Поиск
        t("file_search", "search", "Поиск внутри файлов", "Слово или фраза во всех выбранных и недавних документах, таблицах, PDF", "🔎",
            TEXTY, listOf(Param("query", "Что искать", PKind.TEXT)), "поиск найти слово в файлах", needsFiles = false),

        // ── Облако
        t("cloud_save", "cloud", "Сохранить в Яндекс Диск", "Загрузка по WebDAV с паролем приложения", "☁",
            params = listOf(Param("folder", "Папка на Диске", PKind.TEXT, "Office Studio")), keywords = "облако яндекс диск загрузить"),
        t("share", "cloud", "Отправить", "Почта, Telegram, WhatsApp, ВКонтакте — любой app через «Поделиться»", "📤", keywords = "отправить поделиться почта телеграм"),

        // ── Проверка
        t("spell_check", "proof", "Проверка орфографии", "Ошибки с вариантами; без интернета, с интернетом — точнее", "✔",
            DOCS + SLIDES, listOf(Param("fix", "Исправить сразу", PKind.BOOL, "false"), Param("online", "Уточнить через Яндекс Спеллер", PKind.BOOL, "true")),
            "орфография ошибки проверить"),
        t("style_check", "proof", "Канцелярит и «вода»", "Тяжёлые обороты, длинные фразы, повторы и оценка", "🧼", DOCS, keywords = "канцелярит вода стиль"),
        t("gost_check", "proof", "Оформление по ГОСТ", "Проверить и исправить шрифт, интервал, поля, отступы", "📏",
            setOf("docx", "odt", "rtf"), listOf(Param("fix", "Исправить", PKind.BOOL, "true")), "гост оформление реферат курсовая"),

        // ── Языки
        t("doc_translate", "lang", "Перевести документ", "Перевод с сохранением заголовков, списков и таблиц", "🌐",
            DOCS + PDF + SLIDES + SHEETS, listOf(Param("lang", "На какой язык", PKind.CHOICE, "Английский", LANGS)), "перевести перевод на английский", needsFiles = false),
        t("translit", "lang", "Транслитерация", "Для загранпаспорта, ссылок и имён файлов; обратно в кириллицу", "🔤",
            DOCS, listOf(Param("system", "Система", PKind.CHOICE, TextTools.TRANSLIT_SYSTEMS[0], TextTools.TRANSLIT_SYSTEMS),
                Param("back", "Обратно в кириллицу", PKind.BOOL, "false"), Param("text", "Или просто текст", PKind.MULTILINE, "")), "транслит латиница", needsFiles = false),

        // ── История
        t("history", "history", "История и откат", "Все результаты, версии и прежние файлы — открыть, вернуть, удалить", "↩",
            needsFiles = false, screen = "history", keywords = "история отменить вернуть прошлую версию"),
        t("batch_queue", "history", "Очередь задач", "Что выполняется сейчас, цепочки шагов для многих файлов", "⚙",
            needsFiles = false, screen = "queue", keywords = "очередь пакетно много файлов"),
    )

    val toolMap: Map<String, ToolInfo> = tools.associateBy { it.id }
    val router: Router by lazy { Router(tools, groupMap) }
    fun inGroup(g: String) = tools.filter { it.group == g }
}
