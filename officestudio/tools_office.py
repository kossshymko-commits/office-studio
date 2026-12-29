"""Этап 2: редакторы Word/Excel/PowerPoint, шаблоны, рассылка, автозаполнение."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .core import (
    Param, RunContext, Tool, UserError, app_data_dir, get_setting, register_tool, set_setting,
)

FIELD_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


# ============================================================== поля в .docx

def _iter_paragraphs(doc):
    def from_container(c):
        for p in c.paragraphs:
            yield p
        for t in getattr(c, "tables", []):
            for row in t.rows:
                for cell in row.cells:
                    yield from from_container(cell)
    yield from from_container(doc)
    for s in doc.sections:
        for part in (s.header, s.footer, s.first_page_header, s.first_page_footer):
            try:
                yield from from_container(part)
            except Exception:
                pass


def docx_fields(path: str) -> list[str]:
    from docx import Document
    seen = []
    for p in _iter_paragraphs(Document(path)):
        for m in FIELD_RE.finditer(p.text):
            if m.group(1) not in seen:
                seen.append(m.group(1))
    return seen


def fill_docx(src: str, dst: str, values: dict[str, str]) -> None:
    from docx import Document
    doc = Document(src)
    low = {k.lower(): v for k, v in values.items()}

    def sub(text):
        return FIELD_RE.sub(lambda m: str(low.get(m.group(1).lower(), m.group(0))), text)

    for p in _iter_paragraphs(doc):
        if "{{" not in p.text:
            continue
        ok = True
        for r in p.runs:
            if "{{" in r.text or "}}" in r.text:
                if r.text.count("{{") != r.text.count("}}"):
                    ok = False
                    break
        if ok:
            for r in p.runs:
                if "{{" in r.text:
                    r.text = sub(r.text)
        else:
            full = sub(p.text)
            runs = p.runs
            if runs:
                runs[0].text = full
                for r in runs[1:]:
                    r.text = ""
    doc.save(dst)


def profile_values(profile: str | None = None) -> dict[str, str]:
    profiles = get_setting("profiles", {}) or {}
    out: dict[str, str] = {}
    for name, fields in profiles.items():
        for k, v in fields.items():
            out[f"{name}.{k}"] = v
    if profile and profile in profiles:
        out.update(profiles[profile])
    today = dt.date.today()
    out.setdefault("Дата", today.strftime("%d.%m.%Y"))
    out.setdefault("Год", str(today.year))
    return out


# ============================================================== шаблоны

def templates_dir() -> Path:
    d = app_data_dir() / "templates"
    d.mkdir(parents=True, exist_ok=True)
    return d


def markdown_to_docx(md: str, path: str) -> None:
    from PySide6.QtGui import QTextDocument
    from .editors.docx_io import save_docx
    d = QTextDocument()
    d.setMarkdown(md)
    save_docx(d, path, base_font="Times New Roman", base_size=12)


def ensure_builtin_templates() -> None:
    from .templates_data import TEMPLATES
    for name, md in TEMPLATES.items():
        p = templates_dir() / f"{name}.docx"
        if not p.exists():
            try:
                markdown_to_docx(md, str(p))
            except Exception as e:
                print("шаблон", name, e)


def _template_window(files, main):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
        QMainWindow, QMessageBox, QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget,
    )
    from . import ai
    from .gui import Worker, open_path
    from .core import push_recent, unique_path

    class TemplateWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("📄 Шаблоны документов — Office Studio")
            self.resize(1100, 760)
            ensure_builtin_templates()
            self.lst = QListWidget()
            self.lst.currentRowChanged.connect(self.load)
            left = QWidget()
            ll = QVBoxLayout(left)
            t = QLabel("Шаблоны")
            t.setObjectName("h2")
            ll.addWidget(t)
            ll.addWidget(self.lst, 1)
            for text, fn in (("➕ Свой шаблон (.docx)", self.add_own), ("✨ ИИ: новый шаблон", self.ai_new),
                             ("✎ Открыть в редакторе", self.edit_tpl), ("📂 Папка шаблонов", lambda: open_path(str(templates_dir())))):
                b = QPushButton(text)
                b.clicked.connect(fn)
                ll.addWidget(b)
            hint = QLabel("В своём .docx поля пиши так: {{ФИО}}, {{Дата}}, {{Сумма}} — программа сама найдёт их.")
            hint.setWordWrap(True)
            hint.setObjectName("muted")
            ll.addWidget(hint)

            right = QWidget()
            rl = QVBoxLayout(right)
            top = QHBoxLayout()
            top.addWidget(QLabel("Подставить данные из профиля:"))
            self.prof = QComboBox()
            self.prof.addItem("—")
            self.prof.addItems(list((get_setting("profiles", {}) or {}).keys()))
            self.prof.currentTextChanged.connect(self.autofill)
            top.addWidget(self.prof)
            pb = QPushButton("🧾 Мои данные…")
            pb.clicked.connect(lambda: main.open_tool("autofill") if main else None)
            top.addWidget(pb)
            top.addStretch(1)
            rl.addLayout(top)
            self.form_host = QScrollArea()
            self.form_host.setWidgetResizable(True)
            rl.addWidget(self.form_host, 1)
            airow = QHBoxLayout()
            self.ai_edit = QLineEdit()
            self.ai_edit.setPlaceholderText("✨ ИИ заполнит поля: «договор на дизайн логотипа для ООО Ромашка, 500 рублей, срок 10 дней»")
            self.ai_edit.returnPressed.connect(self.ai_fill)
            airow.addWidget(self.ai_edit, 1)
            ab = QPushButton("Заполнить")
            ab.setObjectName("primary")
            ab.clicked.connect(self.ai_fill)
            airow.addWidget(ab)
            rl.addLayout(airow)
            self.ai_lbl = QLabel("")
            self.ai_lbl.setObjectName("muted")
            self.ai_lbl.setWordWrap(True)
            rl.addWidget(self.ai_lbl)
            br = QHBoxLayout()
            for text, fn in (("📝 Создать Word", lambda: self.make("docx")), ("📕 Создать PDF", lambda: self.make("pdf")),
                             ("✎ Создать и открыть в редакторе", lambda: self.make("edit"))):
                b = QPushButton(text)
                b.setObjectName("primary" if "Word" in text else "")
                b.clicked.connect(fn)
                br.addWidget(b)
            rl.addLayout(br)
            sp = QSplitter()
            sp.addWidget(left)
            sp.addWidget(right)
            sp.setSizes([300, 800])
            self.setCentralWidget(sp)
            self.edits: dict[str, QLineEdit] = {}
            self.reload()

        def reload(self, select: str | None = None):
            self.files = sorted(templates_dir().glob("*.docx"))
            self.lst.clear()
            for f in self.files:
                self.lst.addItem(f.stem)
            idx = next((i for i, f in enumerate(self.files) if f.stem == select), 0)
            self.lst.setCurrentRow(idx)

        def current(self) -> Path | None:
            i = self.lst.currentRow()
            return self.files[i] if 0 <= i < len(self.files) else None

        def load(self, i):
            p = self.current()
            if not p:
                return
            fields = docx_fields(str(p))
            w = QWidget()
            form = QFormLayout(w)
            old = {k: e.text() for k, e in self.edits.items()}
            self.edits = {}
            for f in fields:
                e = QLineEdit(old.get(f, ""))
                self.edits[f] = e
                form.addRow(f + ":", e)
            if not fields:
                form.addRow(QLabel("В этом шаблоне нет полей {{…}}."))
            self.form_host.setWidget(w)
            self.autofill()

        def autofill(self, *_):
            prof = self.prof.currentText()
            vals = profile_values(None if prof == "—" else prof)
            low = {k.lower(): v for k, v in vals.items()}
            for k, e in self.edits.items():
                if not e.text() and k.lower() in low:
                    e.setText(str(low[k.lower()]))

        def add_own(self):
            import shutil
            p, _ = QFileDialog.getOpenFileName(self, "Свой шаблон", "", "Word (*.docx)")
            if p:
                dst = unique_path(templates_dir() / Path(p).name)
                shutil.copy(p, dst)
                self.reload(dst.stem)

        def edit_tpl(self):
            p = self.current()
            if p and main:
                main.open_tool("word_editor", [str(p)])

        def ai_new(self):
            if not ai.is_configured():
                QMessageBox.information(self, "ИИ", "Сначала вставь ключ ИИ в ⚙ Настройках.")
                return
            text, ok = QInputDialog.getText(self, "Новый шаблон", "Какой документ нужен? (например: договор аренды квартиры)")
            if not ok or not text.strip():
                return
            self.ai_lbl.setText("ИИ составляет шаблон…")
            sys = ("Составь шаблон документа в Markdown на русском. Изменяемые места пиши как {{Поле}} с понятными "
                   "русскими именами полей (ФИО, Дата, Сумма, Адрес…). Только документ, без пояснений.")
            w = Worker(ai.chat, [{"role": "user", "content": text}], sys)
            w.done.connect(lambda md: self._ai_new_done(text, md))
            w.failed.connect(lambda m: self.ai_lbl.setText("✖ " + m.split("\n\n")[0]))
            self._w = w
            w.start()

        def _ai_new_done(self, name, md):
            md = re.sub(r"^```\w*\n|```$", "", md.strip())
            safe = re.sub(r'[\\/:*?"<>|]', "", name.strip())[:60] or "Шаблон"
            dst = unique_path(templates_dir() / f"{safe}.docx")
            markdown_to_docx(md, str(dst))
            self.ai_lbl.setText(f"✔ Шаблон «{dst.stem}» готов.")
            self.reload(dst.stem)

        def ai_fill(self):
            req = self.ai_edit.text().strip()
            if not req or not self.edits:
                return
            if not ai.is_configured():
                self.ai_lbl.setText("Сначала вставь ключ ИИ в ⚙ Настройках.")
                return
            self.ai_lbl.setText("ИИ заполняет…")
            cur = {k: e.text() for k, e in self.edits.items()}
            sys = ("Заполни поля шаблона документа по описанию пользователя. Верни ТОЛЬКО JSON {\"поле\": \"значение\"} "
                   "для тех полей, которые можно заполнить. Суммы прописью пиши по-русски. Не выдумывай реквизиты, "
                   "номера счетов и паспортные данные — оставь такие поля пустыми.")
            user = f"Шаблон: {self.current().stem}\nПоля и текущие значения: {cur}\nОписание: {req}"
            w = Worker(ai.ask_json, sys, user)
            w.done.connect(self._ai_fill_done)
            w.failed.connect(lambda m: self.ai_lbl.setText("✖ " + m.split("\n\n")[0]))
            self._w2 = w
            w.start()

        def _ai_fill_done(self, data):
            n = 0
            low = {k.lower(): e for k, e in self.edits.items()}
            for k, v in (data or {}).items():
                e = low.get(str(k).lower())
                if e is not None and v not in (None, ""):
                    e.setText(str(v))
                    n += 1
            self.ai_lbl.setText(f"✔ Заполнено полей: {n}. Проверь и создай документ.")

        def make(self, kind):
            p = self.current()
            if not p:
                return
            vals = {k: e.text() for k, e in self.edits.items()}
            first = next((v for v in vals.values() if v), "")
            base = f"{p.stem} {first}".strip()[:80]
            base = re.sub(r'[\\/:*?"<>|]', "", base)
            out_dir = Path(get_setting("output_folder") or "") if get_setting("output_mode") == "folder" else \
                Path.home() / "Documents" / "Office Studio"
            out_dir.mkdir(parents=True, exist_ok=True)
            dst = unique_path(out_dir / f"{base}.docx")
            fill_docx(str(p), str(dst), vals)
            result = dst
            if kind == "pdf":
                from .office_engine import to_pdf
                try:
                    result = to_pdf(dst, dst.with_suffix(".pdf"))
                except Exception as e:
                    QMessageBox.warning(self, "PDF", str(e))
                    return
            push_recent("recent_outputs", [str(result)])
            if main:
                main.refresh_recent()
            if kind == "edit" and main:
                main.open_tool("word_editor", [str(dst)])
            else:
                open_path(str(result))
            self.ai_lbl.setText(f"✔ Готово: {result}")

    return TemplateWindow()


def _profiles_window(files, main):
    from PySide6.QtWidgets import (
        QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
        QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget,
    )
    from .templates_data import PROFILE_FIELDS

    class Profiles(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("🧾 Мои данные для автозаполнения — Office Studio")
            self.resize(860, 640)
            self.data = dict(get_setting("profiles", {}) or {})
            if not self.data:
                self.data = {"Я": {}, "Моя фирма": {}}
            self.lst = QListWidget()
            self.lst.currentRowChanged.connect(self.show_profile)
            left = QWidget()
            ll = QVBoxLayout(left)
            ll.addWidget(QLabel("Профили"))
            ll.addWidget(self.lst, 1)
            for t, fn in (("➕ Профиль", self.add), ("✕ Удалить", self.remove), ("➕ Своё поле", self.add_field)):
                b = QPushButton(t)
                b.clicked.connect(fn)
                ll.addWidget(b)
            self.host = QScrollArea()
            self.host.setWidgetResizable(True)
            right = QWidget()
            rl = QVBoxLayout(right)
            info = QLabel("Эти данные сами подставятся в шаблоны: поле {{ФИО}} возьмёт значение из выбранного профиля, "
                          "а {{Моя фирма.УНП/ИНН}} — из профиля «Моя фирма». Хранятся только на этом компьютере.")
            info.setWordWrap(True)
            info.setObjectName("muted")
            rl.addWidget(info)
            rl.addWidget(self.host, 1)
            sv = QPushButton("💾 Сохранить")
            sv.setObjectName("primary")
            sv.clicked.connect(self.save)
            rl.addWidget(sv)
            sp = QSplitter()
            sp.addWidget(left)
            sp.addWidget(right)
            sp.setSizes([220, 640])
            self.setCentralWidget(sp)
            self.edits = {}
            self.cur = None
            self.refresh()

        def refresh(self, sel=0):
            self.lst.blockSignals(True)
            self.lst.clear()
            self.lst.addItems(list(self.data))
            self.lst.blockSignals(False)
            self.lst.setCurrentRow(sel)
            self.show_profile(sel)

        def stash(self):
            if self.cur is not None and self.cur in self.data:
                self.data[self.cur] = {k: e.text() for k, e in self.edits.items() if e.text()}

        def show_profile(self, i):
            self.stash()
            names = list(self.data)
            if not (0 <= i < len(names)):
                return
            self.cur = names[i]
            w = QWidget()
            f = QFormLayout(w)
            self.edits = {}
            fields = PROFILE_FIELDS + [k for k in self.data[self.cur] if k not in PROFILE_FIELDS]
            for k in fields:
                e = QLineEdit(self.data[self.cur].get(k, ""))
                self.edits[k] = e
                f.addRow(k + ":", e)
            self.host.setWidget(w)

        def add(self):
            n, ok = QInputDialog.getText(self, "Профиль", "Название (например: Клиент Иванов):")
            if ok and n.strip() and n.strip() not in self.data:
                self.stash()
                self.data[n.strip()] = {}
                self.cur = None
                self.refresh(len(self.data) - 1)

        def remove(self):
            if self.cur and len(self.data) > 1:
                if QMessageBox.question(self, "Удалить", f"Удалить профиль «{self.cur}»?") == QMessageBox.Yes:
                    self.data.pop(self.cur, None)
                    self.cur = None
                    self.refresh(0)

        def add_field(self):
            n, ok = QInputDialog.getText(self, "Поле", "Название поля (как в шаблоне, без скобок):")
            if ok and n.strip() and self.cur:
                self.stash()
                self.data[self.cur][n.strip()] = " "
                i = list(self.data).index(self.cur)
                self.cur = None
                self.refresh(i)

        def save(self):
            self.stash()
            set_setting("profiles", self.data)
            self.statusBar().showMessage("Сохранено", 3000)

        def closeEvent(self, e):
            self.save()
            e.accept()

    return Profiles()


# ============================================================== регистрация окон

def _word(files, main):
    from .editors.word_editor import WordEditor
    return WordEditor(files, main)


def _sheet(files, main):
    from .editors.sheet_editor import SheetEditor
    return SheetEditor(files, main)


def _slides(files, main):
    from .editors.slides import SlidesEditor
    return SlidesEditor(files, main)


register_tool(Tool("word_editor", "word", "Редактор документов",
                   "Создание и правка .docx: шрифты, стили, списки, таблицы, картинки, колонтитулы, оглавление, "
                   "поиск и замена, экспорт в PDF. ИИ пишет и правит текст.",
                   lambda ctx: [], inputs=".docx .doc .odt .rtf .txt .md .html .htm", needs_files=False,
                   window="custom", factory=_word, emoji="📝", keywords="ворд word редактор документ текст написать"))
register_tool(Tool("sheet_editor", "excel", "Редактор таблиц",
                   "Открытие и правка .xlsx и .csv: формулы (СУММ, ЕСЛИ, ВПР…), сортировка, фильтр, диаграммы, "
                   "сводные таблицы, объединение листов. ИИ сам считает и строит.",
                   lambda ctx: [], inputs=".xlsx .xlsm .xls .ods .csv .tsv", needs_files=False,
                   window="custom", factory=_sheet, emoji="📊", keywords="эксель excel таблица формулы"))
register_tool(Tool("slides_editor", "slides", "Редактор презентаций",
                   "Создание и правка .pptx, темы оформления, заметки, экспорт в PDF, картинки и видео. "
                   "ИИ делает презентацию по теме.",
                   lambda ctx: [], inputs=".pptx .ppt .odp", needs_files=False,
                   window="custom", factory=_slides, emoji="📽", keywords="презентация powerpoint слайды pptx"))
register_tool(Tool("templates", "templates", "Шаблоны документов",
                   "Резюме, договор, счёт, акт, письмо, заявление и свои шаблоны. ИИ заполняет поля по описанию.",
                   lambda ctx: [], needs_files=False, window="custom", factory=_template_window,
                   emoji="📄", keywords="шаблон договор счёт акт резюме письмо заявление"))
register_tool(Tool("autofill", "autofill", "Мои данные (автозаполнение)",
                   "Справочник ФИО, реквизитов и контактов, которые сами подставляются в шаблоны.",
                   lambda ctx: [], needs_files=False, window="custom", factory=_profiles_window,
                   emoji="🧾", keywords="реквизиты фио данные профиль"))


# ============================================================== рассылка по шаблону

def run_merge(ctx: RunContext) -> list[str]:
    tpl = next((f for f in ctx.files if Path(f).suffix.lower() == ".docx"), None)
    table = next((f for f in ctx.files if Path(f).suffix.lower() in (".xlsx", ".xlsm", ".csv")), None)
    if not tpl or not table:
        raise UserError("Добавь шаблон .docx с полями {{…}} и таблицу .xlsx или .csv, где в первой строке названия полей.")
    from .editors.sheet_editor import load_book
    from .editors.sheet_editor import fmt_value
    book = load_book(table)
    sh = book.sheets[0]
    rows, cols = sh.used()
    heads = [fmt_value(book.value(sh.name, 0, c), None).strip() for c in range(cols)]
    name_col = ctx.p("name_field", "").strip()
    mode = ctx.p("mode", "Отдельные Word")
    prof = profile_values(ctx.p("profile") or None)
    folder = ctx.out_dir_for(table) / f"{Path(tpl).stem} (рассылка)"
    folder.mkdir(exist_ok=True)
    outs, pdfs = [], []
    for r in range(1, rows):
        ctx.progress(r - 1, rows - 1)
        vals = dict(prof)
        vals.update({h: fmt_value(book.value(sh.name, r, c), sh.styles.get((r, c), {}).get("fmt"))
                     for c, h in enumerate(heads) if h})
        if not any(vals.get(h) for h in heads if h):
            continue
        label = vals.get(name_col) or vals.get(heads[0]) or str(r)
        label = re.sub(r'[\\/:*?"<>|]', "", str(label))[:60]
        dst = folder / f"{r:03d} {label}.docx"
        fill_docx(tpl, str(dst), vals)
        if mode == "Отдельные Word":
            outs.append(str(dst))
        else:
            from .office_engine import to_pdf
            pdf = to_pdf(dst, dst.with_suffix(".pdf"), ctx.log)
            dst.unlink(missing_ok=True)
            pdfs.append(str(pdf))
    if mode == "Один PDF" and pdfs:
        from .tools_pdf import merge_pdfs
        res = ctx.out_path(table, "", ".pdf", stem=f"{Path(tpl).stem} (все)")
        merge_pdfs(pdfs, res)
        outs = [str(res)]
        for p in pdfs:
            Path(p).unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass
    elif mode == "Отдельные PDF":
        outs = pdfs
    ctx.log(f"Готово документов: {rows - 1 if mode != 'Один PDF' else 1}")
    return outs


register_tool(Tool("mail_merge", "templates", "Рассылка по шаблону из таблицы",
                   "Шаблон Word с полями {{Имя}}, {{Сумма}}… + таблица Excel: по документу на каждую строку.",
                   run_merge, inputs=".docx .xlsx .xlsm .csv",
                   params=[Param("mode", "Что сделать", "choice", "Отдельные Word", ["Отдельные Word", "Отдельные PDF", "Один PDF"]),
                           Param("name_field", "Столбец для имени файла", "text", "", help="пусто = первый столбец"),
                           Param("profile", "Профиль моих данных", "text", "", help="например: Моя фирма")],
                   emoji="✉", keywords="рассылка слияние mail merge письма договоры пачкой"))


# ============================================================== презентации: из документа, из таблицы, экспорт

def run_slides_from_doc(ctx: RunContext) -> list[str]:
    from .editors.slides import SlideData, build_pptx
    from .textio import extract_text
    from . import ai
    outs = []
    for f in ctx.files:
        slides: list[SlideData] = []
        n = int(ctx.p("count", 10))
        if ai.is_configured() and ctx.p("use_ai", True):
            import json
            text = extract_text(f, limit=50000)
            ctx.log("ИИ собирает слайды…")
            data = ai.ask_json(
                "Сделай презентацию по документу. Верни JSON {\"slides\":[{\"title\":...,\"body\":\"пункт\\nпункт\","
                "\"notes\":...,\"layout\":\"Титульный|Заголовок и текст\"}]}. Пункты короткие, 3-6 на слайд. По-русски.",
                f"Слайдов: около {n}.\n\nДокумент:\n{text}")
            for d in data.get("slides", []):
                slides.append(SlideData(d.get("title", ""), d.get("body", ""), d.get("notes", ""),
                                        d.get("layout") if d.get("layout") in ("Титульный", "Заголовок и текст") else "Заголовок и текст"))
            if not slides:
                ctx.log("ИИ не вернул слайды — собираю по заголовкам и абзацам.")
        if not slides:
            slides = _slides_without_ai(f, n)
        if not slides:
            raise UserError(f"{Path(f).name}: не нашёл заголовков для слайдов.")
        dst = ctx.out_path(f, " (презентация)", ".pptx")
        build_pptx(slides, ctx.p("theme", "Синяя"), str(dst))
        outs.append(str(dst))
        ctx.log(f"Готово: {dst.name}, слайдов {len(slides)}")
    return outs


def _slides_without_ai(f: str, n: int = 10) -> list:
    """Слайды без ИИ: по заголовкам документа, а если их нет — по абзацам (первое предложение — заголовок)."""
    from .editors.slides import SlideData
    from .textio import extract_text
    ext = Path(f).suffix.lower()
    paras: list[tuple[bool, str]] = []
    if ext == ".docx":
        from docx import Document
        for p in Document(f).paragraphs:
            st = (p.style.name or "").lower()
            if p.text.strip():
                paras.append((st.startswith(("heading", "заголовок", "title")), p.text.strip()))
    else:
        paras = [(False, t.strip()) for t in extract_text(f, limit=50000).split("\n") if t.strip()]
    if not paras:
        return []

    def short(t: str) -> str:
        return t if len(t) < 140 else t[:137] + "…"
    slides: list = []
    heads = sum(1 for h, _ in paras if h)
    if heads >= 2:
        cur = None
        for is_h, t in paras:
            if is_h:
                cur = SlideData(t, "")
                slides.append(cur)
            elif cur is not None and len(cur.body.splitlines()) < 6:
                cur.body += short(t) + "\n"
    else:
        body = [t for h, t in paras if not h]
        per = max(1, min(5, -(-len(body) // max(1, n - 1))))
        for i in range(0, len(body), per):
            chunk = body[i:i + per]
            first = re.split(r"(?<=[.!?])\s", chunk[0])[0]
            title = first if len(first) < 70 else first[:67] + "…"
            slides.append(SlideData(title, "\n".join(short(t) for t in chunk)))
    title = next((t for h, t in paras if h), Path(f).stem)
    slides.insert(0, SlideData(title, "", layout="Титульный"))
    return slides[: max(2, n + 1)]


def run_slides_from_table(ctx: RunContext) -> list[str]:
    from .editors.sheet_editor import fmt_value, load_book
    from .editors.slides import SlideData, build_pptx
    outs = []
    for f in ctx.files:
        book = load_book(f)
        sh = book.sheets[0]
        rows, cols = sh.used()
        heads = [fmt_value(book.value(sh.name, 0, c), None) for c in range(cols)]
        slides = [SlideData(ctx.p("title", "") or Path(f).stem, "", layout="Титульный")]
        for r in range(1, rows):
            vals = [fmt_value(book.value(sh.name, r, c), None) for c in range(cols)]
            if not any(vals):
                continue
            body = "\n".join(f"{heads[c]}: {vals[c]}" for c in range(1, cols) if vals[c])
            slides.append(SlideData(vals[0], body))
        dst = ctx.out_path(f, " (слайды)", ".pptx")
        build_pptx(slides, ctx.p("theme", "Синяя"), str(dst))
        outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


def run_slides_export(ctx: RunContext) -> list[str]:
    from .editors.slides import export_images, images_to_video
    import tempfile
    mode = ctx.p("mode", "Картинки PNG")
    outs = []
    for f in ctx.files:
        if mode == "Картинки PNG":
            imgs = export_images(f, ctx.out_dir_for(f) / f"{Path(f).stem} (слайды)", int(ctx.p("dpi", 150)), ctx.log)
            outs += imgs
        else:
            imgs = export_images(f, Path(tempfile.mkdtemp()), 150, ctx.log)
            dst = ctx.out_path(f, "", ".mp4")
            ctx.log("Собираю видео…")
            images_to_video(imgs, str(dst), float(ctx.p("seconds", 4)))
            outs.append(str(dst))
    ctx.log(f"Готово: {len(outs)}")
    return outs


THEMES_LIST = ["Синяя", "Тёмная", "Светлая", "Зелёная", "Бордовая", "Минимализм"]
register_tool(Tool("slides_from_doc", "slides", "Презентация из документа",
                   "Делает слайды из Word, PDF или текста: с ИИ — по смыслу, без ИИ — по заголовкам Word.",
                   run_slides_from_doc, inputs=".docx .pdf .txt .md .doc .odt .rtf",
                   params=[Param("count", "Сколько слайдов (примерно)", "int", 10),
                           Param("theme", "Оформление", "choice", "Синяя", THEMES_LIST),
                           Param("use_ai", "Использовать ИИ", "bool", True)],
                   emoji="📽", keywords="слайды из ворда презентация из текста"))
register_tool(Tool("slides_from_table", "slides", "Слайды из таблицы",
                   "Каждая строка таблицы становится слайдом: первый столбец — заголовок, остальные — пункты.",
                   run_slides_from_table, inputs=".xlsx .xlsm .csv",
                   params=[Param("title", "Название презентации", "text", ""),
                           Param("theme", "Оформление", "choice", "Синяя", THEMES_LIST)],
                   emoji="📽", keywords="слайды из экселя таблицы"))
register_tool(Tool("slides_export", "slides", "Слайды в картинки или видео",
                   "Сохраняет слайды PowerPoint как PNG или собирает из них видео MP4 с плавными переходами.",
                   run_slides_export, inputs=".pptx .ppt .odp",
                   params=[Param("mode", "Во что", "choice", "Картинки PNG", ["Картинки PNG", "Видео MP4"]),
                           Param("seconds", "Секунд на слайд (видео)", "int", 4),
                           Param("dpi", "Качество картинок (DPI)", "int", 150)],
                   emoji="🎞", keywords="слайды в jpg png видео mp4"))
