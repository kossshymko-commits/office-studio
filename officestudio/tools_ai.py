"""Группа 8 (начало): ИИ над текстом документов."""
from __future__ import annotations

from pathlib import Path

from .core import Param, RunContext, Tool, UserError, register_tool
from . import ai
from .textio import extract_text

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
        body = extract_text(f) if f else ""
        ctx.log(f"ИИ работает над {Path(f).name if f else 'просьбой'}…")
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
    run_ai_text, inputs=".docx .pdf .xlsx .pptx .txt .md .csv .html .htm .rtf .odt .doc",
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
