"""Чтение текста из любых файлов (для ИИ и конвертера)."""
from __future__ import annotations

import html
import re
from pathlib import Path

from .core import UserError

TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".log", ".json", ".xml", ".ini", ".py", ".srt"}


def read_text_file(path: str) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1251", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def extract_text(path: str, limit: int | None = 60000) -> str:
    p = Path(path)
    ext = p.suffix.lower()
    text = ""
    if ext in TEXT_EXT:
        text = read_text_file(path)
    elif ext == ".pdf":
        import pymupdf
        with pymupdf.open(path) as d:
            if d.needs_pass:
                raise UserError(f"{p.name} защищён паролем")
            parts = []
            for i, page in enumerate(d):
                parts.append(f"--- Страница {i + 1} ---\n" + page.get_text())
                if limit and sum(map(len, parts)) > limit:
                    break
            text = "\n".join(parts)
    elif ext in (".docx", ".docm"):
        from docx import Document
        d = Document(path)
        parts = [para.text for para in d.paragraphs]
        for t in d.tables:
            for r in t.rows:
                parts.append(" | ".join(c.text for c in r.cells))
        text = "\n".join(parts)
    elif ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=True, read_only=True)
        parts = []
        for ws in wb.worksheets:
            parts.append(f"--- Лист {ws.title} ---")
            for r in ws.iter_rows(values_only=True):
                if any(v is not None for v in r):
                    parts.append("\t".join("" if v is None else str(v) for v in r))
                if limit and sum(map(len, parts)) > limit:
                    break
        text = "\n".join(parts)
    elif ext == ".pptx":
        from pptx import Presentation
        prs = Presentation(path)
        parts = []
        for i, s in enumerate(prs.slides, 1):
            parts.append(f"--- Слайд {i} ---")
            for sh in s.shapes:
                if sh.has_text_frame:
                    parts.append(sh.text_frame.text)
        text = "\n".join(parts)
    elif ext in (".html", ".htm"):
        t = read_text_file(path)
        t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
        t = re.sub(r"(?s)<[^>]+>", " ", t)
        text = html.unescape(re.sub(r"[ \t]+", " ", t))
    elif ext in (".doc", ".rtf", ".odt", ".xls", ".ods", ".ppt", ".odp"):
        import tempfile
        from .office_engine import convert_any
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td) / "x.txt"
            if ext in (".xls", ".ods"):
                dst = Path(td) / "x.csv"
                convert_any(path, "csv", dst)
            elif ext in (".ppt", ".odp"):
                dst = Path(td) / "x.pdf"
                convert_any(path, "pdf", dst)
                return extract_text(str(dst), limit)
            else:
                convert_any(path, "txt", dst)
            text = read_text_file(str(dst))
    else:
        raise UserError(f"Не умею читать текст из {ext or 'этого файла'}")
    if limit and len(text) > limit:
        text = text[:limit] + "\n…[дальше обрезано]"
    return text
