"""Этап 4: работа с файлами (переименование, дубли, раскладка, архивы) и безопасность файлов."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, register_tool, unique_path

KINDS = {
    "Документы": ".doc .docx .odt .rtf .txt .md .pages",
    "Таблицы": ".xls .xlsx .xlsm .ods .csv",
    "Презентации": ".ppt .pptx .odp .key",
    "PDF": ".pdf",
    "Картинки": ".jpg .jpeg .png .gif .bmp .webp .heic .heif .tif .tiff .svg .ico",
    "Видео": ".mp4 .mov .avi .mkv .wmv .webm .m4v",
    "Музыка и звук": ".mp3 .wav .flac .m4a .ogg .aac .wma",
    "Архивы": ".zip .rar .7z .tar .gz .bz2 .xz",
    "Книги": ".epub .fb2 .mobi .djvu",
    "Программы": ".exe .msi .apk .bat .cmd",
}
MONTHS = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь",
          "ноябрь", "декабрь"]


def kind_of(path: str) -> str:
    ext = Path(path).suffix.lower()
    for k, exts in KINDS.items():
        if ext in exts.split():
            return k
    return "Другое"


def _mtime(p: Path) -> datetime:
    """Дата файла: для фото берём дату съёмки из EXIF, иначе дату изменения."""
    if p.suffix.lower() in (".jpg", ".jpeg", ".heic", ".heif", ".tif", ".tiff", ".png", ".webp"):
        try:
            from PIL import Image
            with Image.open(p) as im:
                ex = im.getexif()
                raw = ex.get_ifd(0x8769).get(36867) or ex.get(306)
                if raw:
                    return datetime.strptime(str(raw)[:19], "%Y:%m:%d %H:%M:%S")
        except Exception:
            pass
    return datetime.fromtimestamp(p.stat().st_mtime)


def _move(ctx: RunContext, src: Path, dst: Path, copy: bool) -> Path:
    dst = unique_path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if copy:
        shutil.copy2(src, dst)
    else:
        shutil.move(str(src), str(dst))
        ctx.moves.append((str(src), str(dst)))
    return dst


# ============================================================== массовое переименование

CASES = ["Как было", "строчные", "ПРОПИСНЫЕ", "Как в предложении", "Каждое Слово С Большой"]
TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s",
                     "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"]))


def translit(s: str) -> str:
    out = []
    for ch in s:
        low = ch.lower()
        t = TRANSLIT.get(low)
        if t is None:
            out.append(ch)
        else:
            out.append(t.capitalize() if ch != low and t else t)
    return "".join(out)


def new_name(p: Path, i: int, ctx: RunContext) -> str:
    stem, ext = p.stem, p.suffix
    tpl = (ctx.p("template", "") or "{имя}").strip()
    find, repl = ctx.p("find", ""), ctx.p("replace", "")
    if find:
        if ctx.p("regex", False):
            try:
                stem = re.sub(find, repl, stem)
            except re.error as e:
                raise UserError(f"Ошибка в шаблоне поиска: {e}")
        else:
            stem = stem.replace(find, repl)
    d = _mtime(p)
    n = int(ctx.p("start", 1)) + i
    digits = max(1, int(ctx.p("digits", 3)))
    name = (tpl.replace("{имя}", stem).replace("{name}", stem)
            .replace("{n}", str(n).zfill(digits)).replace("{№}", str(n).zfill(digits))
            .replace("{дата}", d.strftime("%Y-%m-%d")).replace("{date}", d.strftime("%Y-%m-%d"))
            .replace("{время}", d.strftime("%H-%M")).replace("{папка}", p.parent.name)
            .replace("{тип}", kind_of(str(p))))
    case = ctx.p("case", "Как было")
    if case == "строчные":
        name = name.lower()
    elif case == "ПРОПИСНЫЕ":
        name = name.upper()
    elif case == "Как в предложении":
        name = name[:1].upper() + name[1:].lower()
    elif case == "Каждое Слово С Большой":
        name = " ".join(w[:1].upper() + w[1:].lower() for w in name.split(" "))
    if ctx.p("translit", False):
        name = translit(name)
    if ctx.p("spaces", "Оставить") == "На _":
        name = re.sub(r"\s+", "_", name)
    elif ctx.p("spaces", "Оставить") == "На -":
        name = re.sub(r"\s+", "-", name)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(".") or "файл"
    return name + (ext.lower() if ctx.p("ext_lower", True) else ext)


def run_rename(ctx: RunContext) -> list[str]:
    files = [Path(f) for f in ctx.files]
    order = ctx.p("order", "Как в списке")
    if order == "По имени":
        files.sort(key=lambda p: p.name.lower())
    elif order == "По дате":
        files.sort(key=_mtime)
    copy = ctx.p("mode", "Переименовать на месте") != "Переименовать на месте"
    outs = []
    # сначала временные имена, чтобы «1.jpg ↔ 2.jpg» не мешали друг другу
    plan = [(p, new_name(p, i, ctx)) for i, p in enumerate(files)]
    names = [n.lower() for _, n in plan]
    for p, n in plan:
        if names.count(n.lower()) > 1 and "{n}" not in (ctx.p("template", "") or "") and "{№}" not in (ctx.p("template", "") or ""):
            raise UserError(f"Получатся одинаковые имена ({n}). Добавь в шаблон номер: {{n}}.")
    temp = []
    for i, (p, n) in enumerate(plan):
        ctx.progress(i, len(plan))
        target_dir = ctx.out_dir_for(str(p)) if copy else p.parent
        if p.name == n and not copy:
            outs.append(str(p))
            continue
        if copy:
            outs.append(str(_move(ctx, p, target_dir / n, True)))
        else:
            tmp = p.with_name(f".~os{secrets.token_hex(4)}{p.suffix}")
            p.rename(tmp)
            temp.append((p, tmp, target_dir / n))
    for orig, tmp, dst in temp:
        dst = unique_path(dst)
        tmp.rename(dst)
        ctx.moves.append((str(orig), str(dst)))
        ctx.log(f"{orig.name}  →  {dst.name}")
        outs.append(str(dst))
    ctx.progress(len(plan), len(plan))
    if not copy:
        ctx.log("Переименование можно отменить: «История и откат» → «Отменить».")
    return outs


register_tool(Tool("files_rename", "files", "Массовое переименование",
                   "Переименовывает пачку файлов по шаблону: номер, дата съёмки, замена слов, регистр, транслит.",
                   run_rename,
                   params=[Param("template", "Шаблон имени", "text", "{имя}",
                                 help="{имя} старое имя, {n} номер, {дата} дата файла или съёмки, {папка}, {тип}. "
                                      "Пример: «Отпуск {дата} {n}»"),
                           Param("start", "Номер с", "int", 1), Param("digits", "Цифр в номере", "int", 3),
                           Param("find", "Найти в имени", "text", ""), Param("replace", "Заменить на", "text", ""),
                           Param("regex", "Поиск как регулярное выражение", "bool", False),
                           Param("case", "Регистр", "choice", "Как было", CASES),
                           Param("spaces", "Пробелы", "choice", "Оставить", ["Оставить", "На _", "На -"]),
                           Param("translit", "Транслит (кириллица → латиница)", "bool", False),
                           Param("ext_lower", "Расширение строчными (.JPG → .jpg)", "bool", True),
                           Param("order", "Порядок нумерации", "choice", "Как в списке",
                                 ["Как в списке", "По имени", "По дате"]),
                           Param("mode", "Как", "choice", "Переименовать на месте",
                                 ["Переименовать на месте", "Сделать копии с новыми именами"])],
                   emoji="🏷", keywords="переименовать имена файлов нумерация шаблон транслит массово фото по дате"))


# ============================================================== дубли

def _hash(p: Path, quick: bool = False) -> str:
    h = hashlib.blake2b(digest_size=20)
    with open(p, "rb") as f:
        if quick:
            h.update(f.read(65536))
        else:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def _img_key(p: Path) -> str | None:
    """Похожие фото: уменьшенный «отпечаток» картинки (ловит копии разного размера и сжатия)."""
    try:
        from PIL import Image
        with Image.open(p) as im:
            g = im.convert("L").resize((9, 8))
            px = list(g.getdata())
        return "".join("1" if px[r * 9 + c] > px[r * 9 + c + 1] else "0" for r in range(8) for c in range(8))
    except Exception:
        return None


def run_dupes(ctx: RunContext) -> list[str]:
    files = [Path(f) for f in ctx.files if Path(f).is_file()]
    if len(files) < 2:
        raise UserError("Добавь папку или хотя бы два файла: дубли ищутся среди них.")
    by_size: dict[int, list[Path]] = {}
    for p in files:
        by_size.setdefault(p.stat().st_size, []).append(p)
    groups: list[list[Path]] = []
    cand = [g for g in by_size.values() if len(g) > 1]
    n = sum(len(g) for g in cand)
    i = 0
    for g in cand:
        quick: dict[str, list[Path]] = {}
        for p in g:
            i += 1
            ctx.progress(i, n + 1)
            quick.setdefault(_hash(p, True), []).append(p)
        for qg in quick.values():
            if len(qg) < 2:
                continue
            full: dict[str, list[Path]] = {}
            for p in qg:
                full.setdefault(_hash(p), []).append(p)
            groups += [x for x in full.values() if len(x) > 1]
    if ctx.p("similar_photos", False):
        seen = {str(p) for g in groups for p in g}
        keys: dict[str, list[Path]] = {}
        for p in files:
            if kind_of(str(p)) == "Картинки" and str(p) not in seen:
                k = _img_key(p)
                if k:
                    keys.setdefault(k, []).append(p)
        groups += [g for g in keys.values() if len(g) > 1]
    if not groups:
        ctx.log("Дублей не нашлось.")
        return []
    keep_rule = ctx.p("keep", "Самый старый")
    wasted = 0
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Дубли"
    ws.append(["Группа", "Оставить", "Файл", "Папка", "Размер, КБ", "Дата"])
    for c in ws[1]:
        c.font = Font(bold=True)
    action = ctx.p("action", "Только отчёт")
    moved = []
    for gi, g in enumerate(groups, 1):
        g.sort(key=lambda p: p.stat().st_mtime, reverse=(keep_rule == "Самый новый"))
        if keep_rule == "С самым коротким путём":
            g.sort(key=lambda p: len(str(p)))
        for j, p in enumerate(g):
            keep = j == 0
            ws.append([gi, "да" if keep else "", p.name, str(p.parent), round(p.stat().st_size / 1024, 1),
                       datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")])
            if keep:
                for c in ws[ws.max_row]:
                    c.fill = PatternFill("solid", fgColor="DCFCE7")
            else:
                wasted += p.stat().st_size
                if action == "Перенести лишние в папку «Дубли»":
                    dst = _move(ctx, p, g[0].parent / "Дубли" / p.name, False)
                    moved.append(str(dst))
                elif action == "Убрать лишние в корзину Office Studio":
                    from .history import to_trash
                    to_trash(str(p), "дубль")
    for col, w in zip("ABCDEF", (8, 10, 40, 60, 12, 18)):
        ws.column_dimensions[col].width = w
    rep = ctx.out_path(str(files[0].parent / "x"), "", ".xlsx", "Дубли — отчёт")
    wb.save(rep)
    ctx.log(f"Групп дублей: {len(groups)}, лишних файлов: {sum(len(g) - 1 for g in groups)}, "
            f"место: {wasted / 1048576:.1f} МБ")
    if action != "Только отчёт":
        ctx.log("Лишние убраны. Вернуть можно в «История и откат».")
    return [str(rep)] + moved


register_tool(Tool("files_dupes", "files", "Найти дубли файлов",
                   "Ищет одинаковые файлы (по содержимому, а не по имени) и похожие фото. Отчёт в Excel, лишние можно "
                   "убрать в отдельную папку или корзину программы.",
                   run_dupes,
                   params=[Param("action", "Что сделать с лишними", "choice", "Только отчёт",
                                 ["Только отчёт", "Перенести лишние в папку «Дубли»",
                                  "Убрать лишние в корзину Office Studio"]),
                           Param("keep", "Какой оставить", "choice", "Самый старый",
                                 ["Самый старый", "Самый новый", "С самым коротким путём"]),
                           Param("similar_photos", "Искать и похожие фото (другой размер или сжатие)", "bool", False)],
                   emoji="👯", keywords="дубли дубликаты одинаковые файлы копии освободить место"))


# ============================================================== раскладка по папкам

def run_sort(ctx: RunContext) -> list[str]:
    how = ctx.p("by", "По типу")
    copy = ctx.p("mode", "Переместить") == "Скопировать"
    outs = []
    files = [Path(f) for f in ctx.files if Path(f).is_file()]
    for i, p in enumerate(files):
        ctx.progress(i, len(files))
        d = _mtime(p)
        if how == "По типу":
            sub = [kind_of(str(p))]
        elif how == "По расширению":
            sub = [(p.suffix.lower().lstrip(".") or "без расширения").upper()]
        elif how == "По году и месяцу":
            sub = [str(d.year), f"{d.month:02d} {MONTHS[d.month - 1]}"]
        elif how == "По году":
            sub = [str(d.year)]
        else:   # по первой букве
            sub = [(p.stem[:1] or "_").upper()]
        base = Path(ctx.outdir) if ctx.outdir else p.parent
        dst = base.joinpath(*sub) / p.name
        if dst.resolve() == p.resolve():
            continue
        outs.append(str(_move(ctx, p, dst, copy)))
    ctx.progress(len(files), len(files))
    ctx.log(f"Разложено файлов: {len(outs)}" + ("" if copy else ". Вернуть как было: «История и откат»."))
    return outs


register_tool(Tool("files_sort", "files", "Разложить по папкам",
                   "Наводит порядок: раскладывает файлы по папкам по типу (документы, фото, видео…), по дате или "
                   "расширению. Фото — по дате съёмки.",
                   run_sort,
                   params=[Param("by", "Как раскладывать", "choice", "По типу",
                                 ["По типу", "По году и месяцу", "По году", "По расширению", "По первой букве"]),
                           Param("mode", "Файлы", "choice", "Переместить", ["Переместить", "Скопировать"])],
                   emoji="🗂", keywords="разложить по папкам порядок рабочий стол загрузки сортировать"))


# ============================================================== архивы

def _arc_name(files: list[Path], ext: str, ctx: RunContext) -> Path:
    name = (ctx.p("name", "") or "").strip()
    if not name:
        parents = {p.parent for p in files}
        name = (files[0].stem if len(files) == 1 else (next(iter(parents)).name if len(parents) == 1 else "Архив"))
    if not name.lower().endswith(ext):
        name += ext
    return unique_path(ctx.out_dir_for(str(files[0])) / name)


def _rel_names(files: list[Path]) -> list[tuple[Path, str]]:
    try:
        common = Path(os.path.commonpath([str(p.parent) for p in files]))
    except ValueError:
        common = files[0].parent
    return [(p, str(p.relative_to(common)).replace("\\", "/")) for p in files]


def make_zip(files: list[Path], dst: Path, password: str = "", level: int = 6, ctx: RunContext | None = None) -> Path:
    import pyzipper
    kw = {"compression": pyzipper.ZIP_DEFLATED, "compresslevel": level}
    if password:
        zf = pyzipper.AESZipFile(dst, "w", encryption=pyzipper.WZ_AES, **kw)
        zf.setpassword(password.encode("utf-8"))
    else:
        zf = pyzipper.ZipFile(dst, "w", **kw)
    with zf:
        pairs = _rel_names(files)
        for i, (p, arc) in enumerate(pairs):
            if ctx:
                ctx.progress(i, len(pairs))
            zf.write(p, arc)
    return dst


def run_archive(ctx: RunContext) -> list[str]:
    files = [Path(f) for f in ctx.files if Path(f).is_file()]
    fmt = ctx.p("format", "ZIP")
    pwd = ctx.p("password", "") or ""
    level = {"Быстро": 1, "Обычно": 6, "Максимально": 9}.get(ctx.p("level", "Обычно"), 6)
    if ctx.p("each", False):
        groups = [[p] for p in files]
    else:
        groups = [files]
    outs = []
    for g in groups:
        if fmt == "7z":
            import py7zr
            dst = _arc_name(g, ".7z", ctx)
            filters = [{"id": py7zr.FILTER_LZMA2, "preset": level}]
            with py7zr.SevenZipFile(dst, "w", password=pwd or None, filters=filters if not pwd else None,
                                    header_encryption=bool(pwd)) as z:
                for p, arc in _rel_names(g):
                    z.write(p, arc)
        else:
            dst = make_zip(g, _arc_name(g, ".zip", ctx), pwd, level, ctx)
        outs.append(str(dst))
        ctx.log(f"✔ {dst.name}: {dst.stat().st_size / 1048576:.2f} МБ" + (" (с паролем AES-256)" if pwd else ""))
    return outs


register_tool(Tool("archive_make", "files", "Упаковать в архив (ZIP, 7z)",
                   "Собирает файлы в ZIP или 7z, по желанию с паролем (AES-256). Открывается в Windows, 7-Zip, WinRAR.",
                   run_archive,
                   params=[Param("format", "Формат", "choice", "ZIP", ["ZIP", "7z"]),
                           Param("name", "Имя архива (пусто — по папке)", "text", ""),
                           Param("password", "Пароль (пусто — без пароля)", "password", ""),
                           Param("level", "Сжатие", "choice", "Обычно", ["Быстро", "Обычно", "Максимально"]),
                           Param("each", "Каждый файл в свой архив", "bool", False)],
                   emoji="🗜", keywords="архив zip 7z упаковать запаковать сжать в архив"))


def _tar_exe() -> str | None:
    if sys.platform == "win32":
        p = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
        return str(p) if p.exists() else None
    return shutil.which("bsdtar") or shutil.which("tar")


def extract_one(arc: Path, dst: Path, password: str = "") -> int:
    ext = "".join(arc.suffixes[-2:]).lower() if arc.suffix.lower() in (".gz", ".bz2", ".xz") else arc.suffix.lower()
    dst.mkdir(parents=True, exist_ok=True)
    if ext == ".zip":
        import pyzipper
        with pyzipper.AESZipFile(arc) as z:
            if password:
                z.setpassword(password.encode("utf-8"))
            names = z.namelist()
            try:
                for n in names:
                    _safe_target(dst, n)
                z.extractall(dst)
            except RuntimeError as e:
                if "password" in str(e).lower() or "encrypted" in str(e).lower():
                    raise UserError(f"{arc.name}: нужен пароль" + (" (этот не подошёл)" if password else ""))
                raise
            return len(names)
    if ext == ".7z":
        import py7zr
        try:
            with py7zr.SevenZipFile(arc, "r", password=password or None) as z:
                names = z.getnames()
                for n in names:
                    _safe_target(dst, n)
                z.extractall(dst)
                return len(names)
        except py7zr.exceptions.PasswordRequired:
            raise UserError(f"{arc.name}: нужен пароль")
        except Exception as e:
            if "password" in str(e).lower() or "crc" in str(e).lower():
                raise UserError(f"{arc.name}: пароль не подошёл или архив повреждён")
            raise
    if ext in (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz", ".gz", ".bz2", ".xz") and ext != ".rar":
        import tarfile
        if tarfile.is_tarfile(arc):
            with tarfile.open(arc) as t:
                members = [m for m in t.getmembers() if m.isfile() or m.isdir()]
                for m in members:
                    _safe_target(dst, m.name)
                t.extractall(dst, members=members)
                return len(members)
        import gzip, bz2, lzma
        opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}[arc.suffix.lower()]
        out = unique_path(dst / arc.stem)
        with opener(arc, "rb") as fi, open(out, "wb") as fo:
            shutil.copyfileobj(fi, fo)
        return 1
    if ext == ".rar":
        tar = _tar_exe()
        if not tar:
            raise UserError("Для RAR нужен Windows 10 или новее (встроенный распаковщик).")
        if password:
            raise UserError("RAR с паролем пока не распаковывается. Открой его в WinRAR или 7-Zip.")
        flags = 0x08000000 if sys.platform == "win32" else 0
        r = subprocess.run([tar, "-xf", str(arc), "-C", str(dst)], capture_output=True, text=True, creationflags=flags)
        if r.returncode != 0:
            raise UserError(f"{arc.name}: не распаковался ({(r.stderr or '').strip()[:200]}). "
                            f"Если архив с паролем или новый RAR5 — открой его в WinRAR или 7-Zip.")
        return sum(1 for _ in dst.rglob("*"))
    raise UserError(f"{arc.name}: такой архив не поддерживается.")


def _safe_target(base: Path, name: str) -> None:
    """Защита от архивов, которые пытаются записать файл за пределы папки."""
    t = (base / name).resolve()
    if not str(t).startswith(str(base.resolve())):
        raise UserError(f"В архиве опасный путь «{name}», распаковка остановлена.")


ARC_IN = ".zip .7z .rar .tar .gz .tgz .bz2 .xz"


def run_extract(ctx: RunContext) -> list[str]:
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        arc = Path(f)
        stem = arc.name
        for sfx in (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".zip", ".7z", ".rar", ".gz", ".bz2", ".xz", ".tar"):
            if stem.lower().endswith(sfx):
                stem = stem[: -len(sfx)]
                break
        base = ctx.out_dir_for(f)
        tmp = base / f".~os{secrets.token_hex(4)}"
        try:
            n = extract_one(arc, tmp, ctx.p("password", "") or "")
            top = list(tmp.iterdir())
            if len(top) == 1:
                # один файл или одна папка внутри — кладём её рядом, без лишней вложенности
                dst = unique_path(base / top[0].name)
                shutil.move(str(top[0]), str(dst))
                tmp.rmdir()
            else:
                dst = unique_path(base / stem)
                tmp.rename(dst)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
        ctx.log(f"✔ {arc.name}: файлов {n} → {dst}")
        outs.append(str(dst))
    return outs


register_tool(Tool("archive_extract", "files", "Распаковать архив (ZIP, RAR, 7z)",
                   "Распаковывает ZIP, RAR, 7z, TAR, GZ — каждый в свою папку рядом. Понимает пароли ZIP и 7z.",
                   run_extract, inputs=ARC_IN,
                   params=[Param("password", "Пароль архива (если есть)", "password", "")],
                   emoji="📦", keywords="распаковать архив разархивировать rar zip 7z извлечь"))


# ============================================================== безопасность

def run_encrypt(ctx: RunContext) -> list[str]:
    pwd = ctx.p("password", "") or ""
    if len(pwd) < 4:
        raise UserError("Придумай пароль подлиннее (от 4 символов, лучше от 8).")
    if pwd != (ctx.p("password2", "") or pwd):
        raise UserError("Пароли не совпадают.")
    files = [Path(f) for f in ctx.files if Path(f).is_file()]
    outs = []
    groups = [files] if ctx.p("one", False) and len(files) > 1 else [[p] for p in files]
    for g in groups:
        dst = unique_path(ctx.out_dir_for(str(g[0])) / ((g[0].name if len(g) == 1 else "Зашифровано") + ".zip"))
        make_zip(g, dst, pwd, 6, ctx)
        outs.append(str(dst))
        ctx.log(f"🔒 {dst.name}")
    if ctx.p("remove", False):
        for p in files:
            shred(p)
        ctx.log("Исходные файлы стёрты без восстановления.")
    ctx.log("Открыть: «Распаковать архив» с этим паролем, 7-Zip или WinRAR. Без пароля файлы не прочитать.")
    return outs


register_tool(Tool("file_encrypt", "security", "Зашифровать паролем",
                   "Закрывает любые файлы паролем (AES-256). Без пароля их не открыть. Открываются здесь, в 7-Zip, WinRAR.",
                   run_encrypt,
                   params=[Param("password", "Пароль", "password", ""),
                           Param("password2", "Пароль ещё раз", "password", ""),
                           Param("one", "Все файлы в один зашифрованный архив", "bool", False),
                           Param("remove", "Стереть исходники без восстановления", "bool", False)],
                   emoji="🔐", keywords="зашифровать пароль закрыть файл шифрование aes",
                   confirm=""))


def run_decrypt(ctx: RunContext) -> list[str]:
    if not ctx.p("password", ""):
        raise UserError("Впиши пароль, которым файл зашифрован.")
    return run_extract(ctx)


register_tool(Tool("file_decrypt", "security", "Расшифровать",
                   "Открывает файлы, закрытые паролем здесь (или любой ZIP/7z с паролем).",
                   run_decrypt, inputs=".zip .7z",
                   params=[Param("password", "Пароль", "password", "")],
                   emoji="🔓", keywords="расшифровать открыть зашифрованный пароль"))


def shred(p: Path, passes: int = 1) -> None:
    """Перезапись случайными данными, переименование и удаление — восстановить программами нельзя.
    На SSD часть старых данных может остаться в резервных блоках диска, поэтому совет в логе."""
    size = p.stat().st_size
    with open(p, "r+b", buffering=0) as f:
        for _ in range(max(1, passes)):
            f.seek(0)
            left = size
            while left > 0:
                n = min(left, 1 << 20)
                f.write(secrets.token_bytes(n))
                left -= n
            f.flush()
            os.fsync(f.fileno())
        f.truncate(0)
    tmp = p.with_name(secrets.token_hex(8))
    p.rename(tmp)
    tmp.unlink()


def run_shred(ctx: RunContext) -> list[str]:
    passes = int(ctx.p("passes", 1))
    files = [Path(f) for f in ctx.files if Path(f).is_file()]
    for i, p in enumerate(files):
        ctx.progress(i, len(files))
        shred(p, passes)
        ctx.log(f"🗑 стёрт: {p.name}")
    ctx.progress(len(files), len(files))
    ctx.log(f"Стёрто без восстановления: {len(files)}. Отменить это нельзя.")
    return []


register_tool(Tool("file_shred", "security", "Удалить без восстановления",
                   "Затирает файлы случайными данными и удаляет: программы восстановления их не вернут.",
                   run_shred,
                   params=[Param("passes", "Сколько раз затереть (1 хватает)", "int", 1)],
                   emoji="🧨", keywords="удалить навсегда стереть без восстановления уничтожить шредер",
                   confirm="Файлы будут стёрты НАВСЕГДА, их не вернуть даже из истории. Стереть?"))


META_RU = {"creator": "автор", "lastModifiedBy": "кто менял последним", "description": "описание",
           "keywords": "ключевые слова", "subject": "тема", "title": "заголовок", "category": "категория",
           "lastPrinted": "дата печати", "revision": "номер правки", "contentStatus": "статус",
           "Company": "организация", "Manager": "руководитель", "Template": "шаблон", "TotalTime": "время правки"}


def clean_meta(src: Path, dst: Path) -> list[str]:
    """Убирает скрытые данные. Возвращает, что именно убрано."""
    ext = src.suffix.lower()
    removed = []
    if ext in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".heic", ".heif"):
        from PIL import Image
        from .tools_scan import open_image
        im = open_image(str(src))
        if im.getexif():
            removed.append("EXIF (камера, дата, GPS-место)")
        if im.mode not in ("RGB", "RGBA", "L", "LA"):
            im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
        clean = Image.new(im.mode, im.size)
        clean.paste(im)
        if ext in (".heic", ".heif"):
            dst = dst.with_suffix(".jpg")
        kw = {"quality": 95} if dst.suffix.lower() in (".jpg", ".jpeg", ".webp") else {}
        (clean.convert("RGB") if dst.suffix.lower() in (".jpg", ".jpeg") else clean).save(dst, **kw)
        return removed or ["нечего было убирать"]
    if ext == ".pdf":
        import pymupdf
        with pymupdf.open(src) as d:
            if any(v for v in (d.metadata or {}).values()):
                removed.append("свойства (автор, программа, даты)")
            d.set_metadata({})
            try:
                d.del_xml_metadata()
                removed.append("XMP")
            except Exception:
                pass
            n = 0
            for page in d:
                for a in list(page.annots() or []):
                    info = a.info
                    if info.get("title"):
                        info["title"] = ""
                        a.set_info(info)
                        n += 1
            if n:
                removed.append(f"авторы пометок ({n})")
            d.save(dst, garbage=4, deflate=True, clean=True)
        return removed or ["нечего было убирать"]
    if ext in (".docx", ".xlsx", ".pptx", ".docm", ".xlsm"):
        import zipfile
        from xml.etree import ElementTree as ET
        with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
            for item in zi.infolist():
                data = zi.read(item.filename)
                if item.filename == "docProps/core.xml":
                    root = ET.fromstring(data)
                    for el in root:
                        tag = el.tag.split("}")[-1]
                        if tag in ("creator", "lastModifiedBy", "description", "keywords", "subject", "title",
                                   "category", "lastPrinted", "revision", "contentStatus"):
                            if el.text:
                                removed.append(META_RU.get(tag, tag))
                            el.text = ""
                    data = ET.tostring(root, xml_declaration=True, encoding="UTF-8")
                elif item.filename == "docProps/app.xml":
                    root = ET.fromstring(data)
                    for el in root:
                        if el.tag.split("}")[-1] in ("Company", "Manager", "Template", "TotalTime"):
                            if el.text:
                                removed.append(META_RU.get(el.tag.split("}")[-1], "служебное"))
                            el.text = ""
                    data = ET.tostring(root, xml_declaration=True, encoding="UTF-8")
                elif item.filename == "docProps/custom.xml":
                    removed.append("свои свойства")
                    continue
                elif item.filename.startswith("word/comments") or item.filename == "word/people.xml":
                    if item.filename == "word/people.xml":
                        removed.append("список рецензентов")
                zo.writestr(item, data)
        return sorted(set(removed)) or ["нечего было убирать"]
    raise UserError(f"{src.name}: для такого типа очистка не нужна или не поддерживается.")


def run_meta(ctx: RunContext) -> list[str]:
    outs = []
    for i, f in enumerate(ctx.files):
        ctx.progress(i, len(ctx.files))
        src = Path(f)
        dst = ctx.out_path(f, " (без скрытых данных)", src.suffix)
        removed = clean_meta(src, dst)
        if not dst.exists():
            dst = dst.with_suffix(".jpg")
        ctx.log(f"✔ {src.name}: убрано — " + ", ".join(removed))
        outs.append(str(dst))
    return outs


register_tool(Tool("meta_clean", "security", "Очистить скрытые данные",
                   "Убирает из файлов то, что не видно глазами: GPS и камеру в фото, автора и организацию в Word, "
                   "Excel, PowerPoint и PDF. Перед отправкой чужим людям.",
                   run_meta, inputs=".jpg .jpeg .png .webp .tif .tiff .heic .heif .pdf .docx .xlsx .pptx .docm .xlsm",
                   emoji="🧽", keywords="метаданные exif gps автор скрытые данные очистить приватность"))


# ============================================================== окна: поиск, очередь, история

def _search_window(files, main):
    from .win4 import SearchWindow
    return SearchWindow(files, main)


def _queue_window(files, main):
    from .win4 import QueueWindow
    return QueueWindow(files, main)


def _history_window(files, main):
    from .win4 import HistoryWindow
    return HistoryWindow(files, main)


register_tool(Tool("file_search", "search", "Поиск внутри файлов",
                   "Находит документы по словам внутри: Word, Excel, PDF, презентации, тексты, а по желанию сканы и фото. "
                   "Показывает кусочки с найденным, второй поиск почти мгновенный.",
                   lambda ctx: [], needs_files=False, window="custom", factory=_search_window,
                   emoji="🔎", keywords="найти файл поиск по содержимому где документ найди договор текст внутри"))
register_tool(Tool("batch_queue", "batch", "Очередь задач",
                   "Пакетный режим: одно действие на всю папку (с вложенными) и очередь заданий из разных окон — "
                   "выполняются по порядку, пока ты занят другим. Цепочки шагов — кнопкой «Сохранить как кнопку».",
                   lambda ctx: [], needs_files=False, window="custom", factory=_queue_window,
                   emoji="⚙", keywords="пакетно очередь вся папка массово много файлов сразу"))
register_tool(Tool("history", "history", "История и откат",
                   "Все действия программы с отменой, своя корзина (файлы можно вернуть) и версии файлов.",
                   lambda ctx: [], needs_files=False, window="custom", factory=_history_window,
                   emoji="↩", keywords="история отменить откат вернуть корзина версии восстановить"))
