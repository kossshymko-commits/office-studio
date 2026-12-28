"""Голосовой ввод без интернета: микрофон → распознавание речи (Vosk, русская модель внутри программы)."""
from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .core import resource_dir


def model_dir() -> Path | None:
    for d in (resource_dir() / "assets" / "vosk-ru", Path(__file__).resolve().parent.parent / "assets" / "vosk-ru"):
        if (d / "am").exists() or (d / "conf").exists():
            return d
    return None


def available() -> tuple[bool, str]:
    if model_dir() is None:
        return False, "Голосовая модель не найдена в папке программы."
    try:
        import vosk  # noqa: F401
        import sounddevice  # noqa: F401
    except Exception as e:
        return False, f"Голосовой ввод недоступен: {e}"
    return True, ""


_model = None
_model_lock = threading.Lock()


def _get_model():
    global _model
    with _model_lock:
        if _model is None:
            import vosk
            vosk.SetLogLevel(-1)
            _model = vosk.Model(str(model_dir()))
        return _model


class Listener(QObject):
    """Слушает микрофон и шлёт текст по мере распознавания. Останавливается сам после паузы."""
    partial = Signal(str)
    final = Signal(str)
    failed = Signal(str)
    state = Signal(bool)
    level = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.running:
            return
        ok, why = available()
        if not ok:
            self.failed.emit(why)
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        import sounddevice as sd
        import vosk
        self.state.emit(True)
        text_done: list[str] = []
        try:
            rec = vosk.KaldiRecognizer(_get_model(), 16000)
            q: queue.Queue = queue.Queue()

            def cb(indata, frames, t, status):
                q.put(bytes(indata))

            t0 = time.time()
            last_voice = time.time()
            with sd.RawInputStream(samplerate=16000, blocksize=4000, dtype="int16", channels=1, callback=cb):
                while not self._stop.is_set():
                    try:
                        data = q.get(timeout=0.3)
                    except queue.Empty:
                        continue
                    # громкость для анимации кнопки
                    import array
                    a = array.array("h", data)
                    lvl = (sum(abs(x) for x in a[::16]) / max(1, len(a[::16]))) / 6000
                    self.level.emit(min(1.0, lvl))
                    if lvl > 0.06:
                        last_voice = time.time()
                    if rec.AcceptWaveform(data):
                        part = json.loads(rec.Result()).get("text", "")
                        if part:
                            text_done.append(part)
                            self.partial.emit(" ".join(text_done))
                    else:
                        p = json.loads(rec.PartialResult()).get("partial", "")
                        if p:
                            self.partial.emit(" ".join(text_done + [p]))
                    # сам останавливается: 1,8 с тишины после речи или 25 с всего
                    if (text_done and time.time() - last_voice > 1.8) or time.time() - t0 > 25:
                        break
            tail = json.loads(rec.FinalResult()).get("text", "")
            if tail:
                text_done.append(tail)
            self.final.emit(" ".join(text_done).strip())
        except Exception as e:
            msg = str(e)
            if "PortAudio" in msg or "device" in msg.lower() or "Invalid" in msg:
                msg = "Не нашёл микрофон. Подключи микрофон и разреши к нему доступ в настройках Windows."
            self.failed.emit(msg)
        finally:
            self.state.emit(False)
