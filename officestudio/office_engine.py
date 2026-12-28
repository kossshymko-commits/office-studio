"""Перевод офисных форматов: MS Office (если установлен) или LibreOffice."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .core import UserError, get_setting

WORD_EXT = {".doc", ".docx", ".docm", ".rtf", ".odt", ".txt", ".htm", ".html", ".wps", ".dot", ".dotx"}
EXCEL_EXT = {".xls", ".xlsx", ".xlsm", ".ods", ".csv", ".xlsb"}
PPT_EXT = {".ppt", ".pptx", ".pps", ".ppsx", ".odp"}

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def find_soffice() -> str | None:
    custom = get_setting("soffice_path", "")
    if custom and os.path.exists(custom):
        return custom
    for name in ("soffice", "libreoffice"):
        p = shutil.which(name)
        if p:
            return p
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            p = Path(base) / "LibreOffice" / "program" / "soffice.exe"
            if p.exists():
                return str(p)
    return None


def has_ms_office(app: str = "Word.Application") -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg  # noqa
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, app + r"\CLSID")
        return True
    except Exception:
        return False


def _ms_export_pdf(src: Path, dst: Path) -> None:
    import pythoncom  # type: ignore
    import win32com.client  # type: ignore

    pythoncom.CoInitialize()
    try:
        ext = src.suffix.lower()
        if ext in EXCEL_EXT:
            app = win32com.client.DispatchEx("Excel.Application")
            app.Visible = False
            app.DisplayAlerts = False
            try:
                wb = app.Workbooks.Open(str(src), ReadOnly=True)
                wb.ExportAsFixedFormat(0, str(dst))
                wb.Close(False)
            finally:
                app.Quit()
        elif ext in PPT_EXT:
            app = win32com.client.DispatchEx("PowerPoint.Application")
            try:
                pres = app.Presentations.Open(str(src), ReadOnly=True, WithWindow=False)
                pres.SaveAs(str(dst), 32)
                pres.Close()
            finally:
                app.Quit()
        else:
            app = win32com.client.DispatchEx("Word.Application")
            app.Visible = False
            app.DisplayAlerts = 0
            try:
                doc = app.Documents.Open(str(src), ReadOnly=True, ConfirmConversions=False)
                doc.ExportAsFixedFormat(str(dst), 17)
                doc.Close(False)
            finally:
                app.Quit()
    finally:
        pythoncom.CoUninitialize()


def _ms_app_for(ext: str) -> str:
    if ext in EXCEL_EXT:
        return "Excel.Application"
    if ext in PPT_EXT:
        return "PowerPoint.Application"
    return "Word.Application"


def libre_convert(src: Path, fmt: str, dst: Path, log=print) -> Path:
    soffice = find_soffice()
    if not soffice:
        raise UserError(
            "Для этого перевода нужен MS Office или бесплатный LibreOffice. "
            "Установи LibreOffice с libreoffice.org и перезапусти программу "
            "(или укажи путь к soffice.exe в Настройках).")
    with tempfile.TemporaryDirectory() as td:
        profile = Path(td) / "profile"
        outdir = Path(td) / "out"
        outdir.mkdir()
        cmd = [soffice, "--headless", "--norestore", "--nolockcheck",
               f"-env:UserInstallation={profile.as_uri()}",
               "--convert-to", fmt, "--outdir", str(outdir), str(src)]
        log("LibreOffice: перевожу " + src.name)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, creationflags=NO_WINDOW)
        produced = list(outdir.iterdir())
        if not produced:
            raise UserError("LibreOffice не смог перевести файл: " + (r.stderr or r.stdout or "").strip()[:300])
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(produced[0]), str(dst))
    return dst


def to_pdf(src: str | Path, dst: str | Path, log=print) -> Path:
    src, dst = Path(src).resolve(), Path(dst)
    engine = get_setting("office_engine", "auto")
    ext = src.suffix.lower()
    if engine in ("auto", "msoffice") and has_ms_office(_ms_app_for(ext)):
        try:
            log("MS Office: перевожу " + src.name)
            _ms_export_pdf(src, dst.resolve())
            if dst.exists():
                return dst
        except Exception as e:  # падаем на LibreOffice
            if engine == "msoffice":
                raise UserError(f"MS Office не смог перевести файл: {e}")
            log(f"MS Office не справился ({e}), пробую LibreOffice")
    elif engine == "msoffice":
        raise UserError("MS Office не найден на этом компьютере. В Настройках можно выбрать LibreOffice.")
    return libre_convert(src, "pdf", dst, log)


def convert_any(src: str | Path, fmt: str, dst: str | Path, log=print) -> Path:
    """Любой офисный формат в любой через LibreOffice (fmt: docx, odt, rtf, txt, html, xlsx, ods, csv, pptx, odp, pdf)."""
    src, dst = Path(src).resolve(), Path(dst)
    if fmt == "pdf":
        return to_pdf(src, dst, log)
    lo_fmt = {"txt": "txt:Text (encoded):UTF8", "csv": "csv:Text - txt - csv (StarCalc):44,34,76"}.get(fmt, fmt)
    return libre_convert(src, lo_fmt, dst, log)


def engine_status() -> str:
    parts = []
    parts.append("MS Word: " + ("есть" if has_ms_office("Word.Application") else "нет"))
    so = find_soffice()
    parts.append("LibreOffice: " + ("есть" if so else "нет"))
    return ", ".join(parts)
