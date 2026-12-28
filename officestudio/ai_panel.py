"""Боковая панель ИИ для редакторов (Word, Excel, презентации)."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QTextBrowser, QVBoxLayout, QWidget,
)

from . import ai


class AIPanel(QWidget):
    """build_prompt(request) -> (system, user); on_answer(answer, request) -> str | None (что показать)."""

    def __init__(self, presets: list[tuple[str, str]], build_prompt: Callable[[str], tuple[str, str]],
                 on_answer: Callable[[str, str], str | None], hint: str = ""):
        super().__init__()
        self.build_prompt, self.on_answer = build_prompt, on_answer
        self.setMinimumWidth(300)
        self.setMaximumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        t = QLabel("✨ ИИ-помощник")
        t.setObjectName("h2")
        lay.addWidget(t)
        if hint:
            h = QLabel(hint)
            h.setObjectName("muted")
            h.setWordWrap(True)
            lay.addWidget(h)
        grid = QGridLayout()
        # длинные подписи кнопок не помещаются в два столбца — тогда ставим их в один
        ncol = 1 if any(len(lbl) > 13 for lbl, _ in presets) else 2
        for i, (label, prompt) in enumerate(presets):
            b = QPushButton(label)
            b.setToolTip(prompt)
            b.clicked.connect(lambda _=False, p=prompt: self.run(p))
            grid.addWidget(b, i // ncol, i % ncol)
        lay.addLayout(grid)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("Напиши, что сделать… (Ctrl+Enter)")
        self.edit.setFixedHeight(90)
        lay.addWidget(self.edit)
        QShortcut(QKeySequence("Ctrl+Return"), self.edit, activated=self._send)
        self.send = QPushButton("Сделать")
        self.send.setObjectName("primary")
        self.send.clicked.connect(self._send)
        lay.addWidget(self.send)
        self.out = QTextBrowser()
        self.out.setOpenExternalLinks(True)
        lay.addWidget(self.out, 1)
        self.extra = QHBoxLayout()
        lay.addLayout(self.extra)
        self.last_answer = ""

    def add_result_button(self, text: str, fn: Callable[[str], None]) -> QPushButton:
        b = QPushButton(text)
        b.clicked.connect(lambda: self.last_answer and fn(self.last_answer))
        self.extra.addWidget(b)
        return b

    def _send(self):
        t = self.edit.toPlainText().strip()
        if t:
            self.run(t)

    def run(self, request: str):
        from .gui import Worker
        if not ai.is_configured():
            self.out.setPlainText("ИИ не настроен: в главном окне нажми ⚙ Настройки и выбери «Встроенный ИИ».")
            return
        self.send.setEnabled(False)
        self.out.setPlainText("ИИ думает…")
        system, user = self.build_prompt(request)
        jm = "JSON" in system and "MODE:" not in system   # строгий JSON — особенно важно для ИИ на компьютере
        w = Worker(lambda: ai.chat([{"role": "user", "content": user}], system, json_mode=jm))
        w.done.connect(lambda ans: self._done(ans, request))
        w.failed.connect(self._fail)
        self._w = w
        w.start()

    def _done(self, ans: str, request: str):
        self.send.setEnabled(True)
        self.last_answer = ans
        try:
            shown = self.on_answer(ans, request)
        except Exception as e:  # noqa
            shown = f"Не получилось применить ответ: {e}\n\n{ans}"
        if shown is None:
            shown = ans
        self.out.setMarkdown(shown)

    def _fail(self, msg: str):
        self.send.setEnabled(True)
        self.out.setPlainText("✖ " + msg.split("\n\n")[0])
