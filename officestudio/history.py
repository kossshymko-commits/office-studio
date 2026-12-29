"""История и откат: журнал действий, своя корзина, версии файлов."""
from __future__ import annotations

import hashlib
import json
import shutil
import threading
import time
from pathlib import Path

from .core import app_data_dir, get_setting

_lock = threading.Lock()
KEEP_VERSIONS = 20


def _dir(name: str) -> Path:
    d = app_data_dir() / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _journal() -> Path:
    return _dir("history") / "journal.json"


def _load(path: Path) -> list:
    try:
        return json.loads(path.read_text("utf-8"))
    except Exception:
        return []


def _save(path: Path, data: list) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(path)


# ============================================================== журнал действий

def record_run(tool_id: str, title: str, inputs: list[str], outputs: list[str], moves: list | None = None) -> str:
    """Запомнить запуск: что было на входе, что получилось, какие файлы куда переехали."""
    rid = f"{time.time():.3f}"
    item = {"id": rid, "t": time.time(), "tool": tool_id, "title": title,
            "inputs": [str(x) for x in (inputs or [])][:500], "outputs": [str(x) for x in (outputs or [])][:500],
            "moves": [[str(a), str(b)] for a, b in (moves or [])][:5000], "undone": False}
    with _lock:
        data = _load(_journal())
        data.append(item)
        _save(_journal(), data[-500:])
    return rid


def runs() -> list[dict]:
    return list(reversed(_load(_journal())))


def can_undo(item: dict) -> bool:
    if item.get("undone"):
        return False
    return bool(item.get("moves")) or any(Path(o).exists() for o in item.get("outputs", []))


def undo(rid: str) -> tuple[int, list[str]]:
    """Откат запуска: переезды возвращаются назад, новые файлы уходят в корзину Office Studio."""
    done, problems = 0, []
    with _lock:
        data = _load(_journal())
    item = next((x for x in data if x["id"] == rid), None)
    if not item or item.get("undone"):
        return 0, ["Это действие уже отменено или его нет в истории."]
    moved_to = {b for _, b in item.get("moves", [])}
    for a, b in reversed(item.get("moves", [])):
        pa, pb = Path(a), Path(b)
        if not pb.exists():
            problems.append(f"Нет файла {pb.name}: его уже переместили или удалили.")
            continue
        if pa.exists():
            problems.append(f"На старом месте уже есть {pa.name}, оставил как есть.")
            continue
        try:
            pa.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(pb), str(pa))
            done += 1
            try:   # пустые папки, созданные раскладкой, убираем
                if pb.parent != pa.parent and not any(pb.parent.iterdir()):
                    pb.parent.rmdir()
            except Exception:
                pass
        except Exception as e:
            problems.append(f"{pb.name}: {e}")
    for o in item.get("outputs", []):
        if o in moved_to or o in item.get("inputs", []):
            continue
        p = Path(o)
        if p.exists():
            try:
                to_trash(str(p), reason=f"откат: {item.get('title', '')}")
                done += 1
            except Exception as e:
                problems.append(f"{p.name}: {e}")
    with _lock:
        data = _load(_journal())
        for x in data:
            if x["id"] == rid:
                x["undone"] = True
        _save(_journal(), data)
    return done, problems


# ============================================================== своя корзина

def _trash_index() -> Path:
    return _dir("trash") / "index.json"


def to_trash(path: str, reason: str = "") -> dict:
    """Переносит файл в корзину Office Studio (его можно вернуть на место)."""
    p = Path(path)
    tid = f"{time.time():.6f}".replace(".", "")
    dst = _dir("trash") / tid
    dst.mkdir(parents=True, exist_ok=True)
    target = dst / p.name
    shutil.move(str(p), str(target))
    item = {"id": tid, "t": time.time(), "name": p.name, "orig": str(p), "stored": str(target), "reason": reason,
            "size": target.stat().st_size if target.is_file() else 0}
    with _lock:
        data = _load(_trash_index())
        data.append(item)
        _save(_trash_index(), data)
    return item


def trash_items() -> list[dict]:
    return [x for x in reversed(_load(_trash_index())) if Path(x["stored"]).exists()]


def restore_trash(tid: str) -> str:
    with _lock:
        data = _load(_trash_index())
    it = next((x for x in data if x["id"] == tid), None)
    if not it or not Path(it["stored"]).exists():
        raise FileNotFoundError("Файла уже нет в корзине.")
    from .core import unique_path
    dst = unique_path(Path(it["orig"]))
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(it["stored"], str(dst))
    try:
        Path(it["stored"]).parent.rmdir()
    except Exception:
        pass
    with _lock:
        data = [x for x in _load(_trash_index()) if x["id"] != tid]
        _save(_trash_index(), data)
    return str(dst)


def empty_trash(older_days: float = 0) -> int:
    n = 0
    now = time.time()
    keep = []
    with _lock:
        for x in _load(_trash_index()):
            if now - x["t"] >= older_days * 86400:
                shutil.rmtree(Path(x["stored"]).parent, ignore_errors=True)
                n += 1
            else:
                keep.append(x)
        _save(_trash_index(), keep)
    return n


def auto_clean() -> None:
    """Корзина чистится сама: файлы старше 30 дней (настройка trash_days)."""
    try:
        empty_trash(float(get_setting("trash_days", 30)))
    except Exception:
        pass


# ============================================================== версии файлов

def _vdir(path: str) -> Path:
    key = hashlib.sha1(str(Path(path).resolve()).lower().encode("utf-8")).hexdigest()[:16]
    return _dir("versions") / key


def snapshot(path: str, note: str = "") -> str | None:
    """Сохраняет текущий вид файла как версию (перед перезаписью). Одинаковые подряд не дублируются."""
    p = Path(path)
    if not p.is_file() or p.stat().st_size > 300 * 1024 * 1024:
        return None
    d = _vdir(path)
    d.mkdir(parents=True, exist_ok=True)
    meta_f = d / "meta.json"
    meta = _load(meta_f)
    h = hashlib.sha1(p.read_bytes()).hexdigest()
    if meta and meta[-1].get("hash") == h:
        return meta[-1]["stored"]
    stored = d / f"{time.strftime('%Y-%m-%d %H-%M-%S')}{p.suffix}"
    i = 2
    while stored.exists():
        stored = d / f"{time.strftime('%Y-%m-%d %H-%M-%S')} ({i}){p.suffix}"
        i += 1
    shutil.copy2(p, stored)
    meta.append({"t": time.time(), "file": str(p), "stored": str(stored), "hash": h, "size": p.stat().st_size,
                 "note": note})
    for old in meta[:-KEEP_VERSIONS]:
        Path(old["stored"]).unlink(missing_ok=True)
    _save(meta_f, meta[-KEEP_VERSIONS:])
    return str(stored)


def versions(path: str) -> list[dict]:
    return [x for x in reversed(_load(_vdir(path) / "meta.json")) if Path(x["stored"]).exists()]


def all_versioned() -> list[dict]:
    """Файлы, у которых есть версии: путь, сколько версий, когда последняя."""
    out = []
    for d in _dir("versions").iterdir():
        meta = [x for x in _load(d / "meta.json") if Path(x["stored"]).exists()]
        if meta:
            out.append({"file": meta[-1]["file"], "count": len(meta), "t": meta[-1]["t"]})
    return sorted(out, key=lambda x: -x["t"])


def restore_version(path: str, stored: str) -> None:
    """Возвращает файл к версии; текущий вид сначала сохраняется как версия, так что откат тоже отменяется."""
    snapshot(path, "перед возвратом версии")
    shutil.copy2(stored, path)
