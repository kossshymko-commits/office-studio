"""Группа 8 (начало): ИИ над текстом документов."""
from __future__ import annotations

from pathlib import Path

from .core import Param, RunContext, Tool, UserError, register_tool
from . import ai
from .textio import extract_text

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif"}

SYSTEM_TEXT = ("Ты помощник по документам. Выполни просьбу пользователя над текстом документа. "
               "Отвечай по-русски, если просьба не требует другого языка. Выдай только результат, без вступлений.")


def save_text_result(text: str, ctx: RunContext, src: str | None, suffix: str, kind: str) -> str | None:
    if kind == "Только показать":
        return None
    if kind == "Word":
        from docx import Document
        doc = Document()
        for block in text.split("\n"):
            line = block.rstrip()
            if line.startswith("### "):
                doc.add_heading(line[4:], level=3)
            elif line.startswith("## "):
                doc.add_heading(line[3:], level=2)
            elif line.startswith("# "):
                doc.add_heading(line[2:], level=1)
            elif line.startswith(("- ", "* ", "• ")):
                doc.add_paragraph(line[2:].replace("**", ""), style="List Bullet")
            else:
                doc.add_paragraph(line.replace("**", ""))
        dst = ctx.out_path(src, suffix, ".docx")
        doc.save(dst)
    else:
        dst = ctx.out_path(src, suffix, ".txt")
        dst.write_text(text, "utf-8")
    return str(dst)


def run_ai_text(ctx: RunContext) -> list[str]:
    instr = ctx.p("instruction", "").strip()
    if not instr:
        raise UserError("Напиши, что сделать с текстом.")
    outs = []
    files = ctx.files or [None]
    for i, f in enumerate(files):
        ctx.progress(i, len(files))
        ctx.log(f"ИИ работает над {Path(f).name if f else 'просьбой'}…")
        if f and Path(f).suffix.lower() in IMG_EXT:
            # фото или скриншот: ИИ смотрит на картинку сам (встроенный тоже умеет)
            import base64
            import io
            from .tools_scan import open_image
            im = open_image(f).convert("RGB")
            im.thumbnail((1600, 1600))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=88)
            res = ai.chat([{"role": "user", "content": f"Просьба: {instr}\n\nНа картинке — документ или фото «{Path(f).name}»."}],
                          system=SYSTEM_TEXT, images=[base64.b64encode(buf.getvalue()).decode()], mime="image/jpeg")
        else:
            body = extract_text(f) if f else ""
            limit = 14000 if ai.is_local() else 200000   # у ИИ на компьютере память на ~8 тысяч слов
            if len(body) > limit:
                ctx.log(f"Документ длинный: ИИ на компьютере читает первые {limit} знаков.")
                body = body[:limit]
            content = f"Просьба: {instr}\n\n" + (f"Текст документа «{Path(f).name}»:\n{body}" if f else "")
            res = ai.chat([{"role": "user", "content": content}], system=SYSTEM_TEXT)
        ctx.log("— Ответ ИИ —\n" + res.strip()[:4000])
        out = save_text_result(res, ctx, f, " (ИИ)", ctx.p("output", "Word"))
        if out:
            outs.append(out)
    return outs


register_tool(Tool(
    "ai_text", "aitext", "ИИ: сделать с текстом",
    "Пересказ, перевод, исправление ошибок, письмо по документу, список задач — любая просьба над текстом файлов.",
    run_ai_text, inputs=".docx .pdf .xlsx .pptx .txt .md .csv .html .htm .rtf .odt .doc "
                        ".jpg .jpeg .png .bmp .gif .tif .tiff .webp .heic .heif",
    needs_files=False,
    params=[Param("instruction", "Что сделать", "multiline", "Сделай краткий пересказ главного"),
            Param("output", "Куда сохранить", "choice", "Word", ["Word", "TXT", "Только показать"])],
    emoji="🤖", keywords="пересказ перевод исправить ии нейросеть письмо",
))

register_tool(Tool(
    "ai_chat", "aitext", "Чат с ИИ по файлам",
    "Задавай вопросы по документам и получай ответы, ответ можно сохранить в Word.",
    lambda ctx: [], inputs="*", needs_files=False, window="chat",
    emoji="💬", keywords="чат вопрос спросить ии",
))
