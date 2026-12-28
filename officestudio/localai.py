"""Встроенный ИИ: модель и движок Ollama лежат внутри программы, интернет не нужен.

Папка ai/ рядом с OfficeStudio.exe:
    ai/ollama.exe, ai/lib/...   — движок
    ai/models/                  — модель (blobs + manifests)
    ai/model.txt                — имя модели, например qwen3.5:4b
Движок запускается при старте программы на своём порту, чтобы не мешать Ollama, если она уже стоит.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

PORT = 11435
BASE = f"http://127.0.0.1:{PORT}"

_proc: subprocess.Popen | None = None
_lock = threading.Lock()
_state = {"status": "off", "error": ""}   # off | starting | ready | loading | warm | error


def ai_dir() -> Path:
    env = os.environ.get("OFFICESTUDIO_AI_DIR")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "ai"
    return Path(__file__).resolve().parent.parent / "ai-runtime"


def _exe() -> Path | None:
    d = ai_dir()
    for name in ("ollama.exe", "ollama"):
        if (d / name).exists():
            return d / name
    return None


def bundled_model() -> str:
    try:
        return (ai_dir() / "model.txt").read_text("utf-8").strip()
    except Exception:
        return ""


def has_bundled() -> bool:
    return _exe() is not None and bool(bundled_model())


def status() -> dict:
    return dict(_state)


def _get(path: str, timeout: float = 2.0) -> dict | None:
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def is_up() -> bool:
    return _get("/api/version", 1.5) is not None


def ensure_running(timeout: float = 90.0) -> None:
    """Запускает встроенный движок, если он ещё не работает. Ждёт, пока он ответит."""
    from .core import UserError
    global _proc
    with _lock:
        if is_up():
            if _state["status"] in ("off", "starting", "error"):
                _state["status"] = "ready"
            return
        exe = _exe()
        if exe is None:
            raise UserError("Встроенный ИИ не найден в папке программы. Переустанови Office Studio "
                            "или выбери другой ИИ в Настройках.")
        if _proc is None or _proc.poll() is not None:
            env = dict(os.environ)
            env.update({
                "OLLAMA_HOST": f"127.0.0.1:{PORT}",
                "OLLAMA_MODELS": str(ai_dir() / "models"),
                "OLLAMA_KEEP_ALIVE": "20m",
                "OLLAMA_NOPRUNE": "1",
                "OLLAMA_CONTEXT_LENGTH": "8192",
                "OLLAMA_FLASH_ATTENTION": "1",
                "OLLAMA_KV_CACHE_TYPE": "q8_0",
            })
            flags = 0x08000000 if os.name == "nt" else 0   # CREATE_NO_WINDOW
            log = open(Path(os.environ.get("TEMP", "/tmp")) / "officestudio_ai.log", "ab")
            _state["status"] = "starting"
            _proc = subprocess.Popen([str(exe), "serve"], env=env, stdout=log, stderr=log,
                                     stdin=subprocess.DEVNULL, creationflags=flags, cwd=str(exe.parent))
        t0 = time.time()
        while time.time() - t0 < timeout:
            if is_up():
                _state["status"] = "ready"
                return
            if _proc is not None and _proc.poll() is not None:
                break
            time.sleep(0.4)
        _state["status"] = "error"
        _state["error"] = "движок не запустился"
        raise UserError("Встроенный ИИ не запустился. Перезапусти программу; если не поможет — "
                        "посмотри файл officestudio_ai.log во временной папке.")


def warmup() -> None:
    """Заранее загружает модель в память, чтобы первый ответ был быстрым. Тихо, в фоне."""
    def job():
        try:
            ensure_running()
            _state["status"] = "loading"
            body = json.dumps({"model": bundled_model(), "prompt": "", "keep_alive": "20m"}).encode()
            req = urllib.request.Request(BASE + "/api/generate", data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=600) as r:
                r.read()
            _state["status"] = "warm"
        except Exception as e:  # не мешаем работе программы
            _state["status"] = "error"
            _state["error"] = str(e)
    threading.Thread(target=job, daemon=True).start()


def stop() -> None:
    global _proc
    if _proc is not None and _proc.poll() is None:
        try:
            _proc.terminate()
            _proc.wait(5)
        except Exception:
            try:
                _proc.kill()
            except Exception:
                pass
    _proc = None
    _state["status"] = "off"


def gpu_info() -> str:
    """Где работает модель: на видеокарте или процессоре (для окна настроек)."""
    r = _get("/api/ps", 2.0)
    if not r or not r.get("models"):
        return ""
    m = r["models"][0]
    size, vram = m.get("size", 0), m.get("size_vram", 0)
    if not size:
        return ""
    share = round(100 * vram / size)
    return f"на видеокарте {share}%" if share else "на процессоре"
