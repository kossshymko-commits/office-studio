"""ИИ-слой: один интерфейс для Gemini, Claude, OpenAI, DeepSeek, Ollama и любых OpenAI-совместимых."""
from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .core import TOOLS, Tool, UserError, get_setting


@dataclass
class Provider:
    pid: str
    title: str
    kind: str            # gemini | anthropic | openai
    base_url: str
    default_model: str
    needs_key: bool = True
    key_url: str = ""


PROVIDERS: dict[str, Provider] = {p.pid: p for p in [
    Provider("builtin", "Встроенный ИИ (на этом компьютере, без интернета)", "ollama",
             "http://127.0.0.1:11435", "", needs_key=False),
    Provider("gemini", "Google Gemini (есть бесплатный ключ)", "gemini",
             "https://generativelanguage.googleapis.com/v1beta", "gemini-3.8-flash",
             key_url="https://aistudio.google.com/apikey"),
    Provider("anthropic", "Anthropic Claude (платно за запросы)", "anthropic",
             "https://api.anthropic.com/v1", "claude-sonnet-5-6",
             key_url="https://console.anthropic.com/settings/keys"),
    Provider("openai", "OpenAI GPT", "openai", "https://api.openai.com/v1", "gpt-4o-mini",
             key_url="https://platform.openai.com/api-keys"),
    Provider("deepseek", "DeepSeek", "openai", "https://api.deepseek.com/v1", "deepseek-chat",
             key_url="https://platform.deepseek.com/api_keys"),
    Provider("ollama", "Своя Ollama (уже установлена отдельно)", "ollama", "http://localhost:11434", "qwen3.5:4b",
             needs_key=False, key_url="https://ollama.com/download"),
    Provider("lmstudio", "Локально: LM Studio", "openai", "http://localhost:1234/v1", "local-model",
             needs_key=False, key_url="https://lmstudio.ai"),
    Provider("custom", "Другой OpenAI-совместимый", "openai", "https://", "", needs_key=True),
]}


def default_provider() -> str:
    from . import localai
    return "builtin" if localai.has_bundled() else "gemini"


def current_pid() -> str:
    """Выбранный ИИ. Если выбран облачный без ключа, а встроенный есть — работает встроенный."""
    pid = get_setting("ai_provider", "") or default_provider()
    prov = PROVIDERS.get(pid)
    if prov is None:
        return default_provider()
    key = (get_setting("ai_keys", {}) or {}).get(pid, "")
    if prov.needs_key and not key and default_provider() == "builtin":
        return "builtin"
    return pid


def _cfg(pid: str | None = None) -> tuple[Provider, str, str, str]:
    pid = pid or current_pid()
    prov = PROVIDERS.get(pid, PROVIDERS["gemini"])
    key = (get_setting("ai_keys", {}) or {}).get(prov.pid, "")
    if prov.pid == "builtin":
        from . import localai
        return prov, "", localai.bundled_model(), localai.BASE
    model = (get_setting("ai_models", {}) or {}).get(prov.pid, "") or prov.default_model
    base = (get_setting("ai_base_urls", {}) or {}).get(prov.pid, "") or prov.base_url
    return prov, key, model, base.rstrip("/")


def is_local(pid: str | None = None) -> bool:
    return (pid or current_pid()) in ("builtin", "ollama", "lmstudio")


def is_configured() -> bool:
    prov, key, model, base = _cfg()
    if prov.pid == "builtin":
        from . import localai
        return localai.has_bundled()
    return bool(model) and (bool(key) or not prov.needs_key)


def provider_title() -> str:
    return PROVIDERS[current_pid()].title


class _Unreachable(UserError):
    """Облачный ИИ недоступен (нет интернета, блокировка, сбой сервера) — можно перейти на встроенный."""


def _http(url: str, body: dict | None, headers: dict, timeout: int = 180) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    ctx = ssl.create_default_context()
    try:
        import certifi  # type: ignore
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https") else None) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        if e.code in (401, 403):
            raise UserError(f"ИИ не принял ключ (ошибка {e.code}). Проверь ключ в Настройках.\n{detail}")
        if e.code == 429:
            raise UserError("ИИ ответил, что лимит запросов исчерпан. Подожди минуту или смени модель в Настройках.")
        if e.code >= 500:
            raise _Unreachable(f"Ошибка ИИ {e.code}: {detail}")
        raise UserError(f"Ошибка ИИ {e.code}: {detail}")
    except urllib.error.URLError as e:
        raise _Unreachable(f"Не могу связаться с ИИ ({e.reason}). Проверь интернет или адрес в Настройках.")
    except (TimeoutError, ConnectionError) as e:
        raise _Unreachable(f"ИИ не ответил вовремя ({e}).")


def _strip_think(t: str) -> str:
    return re.sub(r"<think>.*?</think>", "", t or "", flags=re.S).strip()


def _chat_ollama(base: str, model: str, messages: list[dict], system: str, temperature: float,
                 json_mode: bool, max_tokens: int, images: list[str] | None = None, local: bool = True) -> str:
    msgs = ([{"role": "system", "content": system}] if system else []) + [dict(m) for m in messages]
    if images:
        msgs[-1]["images"] = images
    body: dict[str, Any] = {"model": model, "messages": msgs, "stream": False, "think": False,
                            "keep_alive": "20m",
                            "options": {"temperature": temperature, "num_ctx": 8192, "num_predict": max_tokens}}
    if json_mode:
        body["format"] = "json"
    try:
        r = _http(f"{base}/api/chat", body, {}, timeout=900)
    except UserError as e:
        if "think" in str(e).lower():          # модель без режима размышлений
            body.pop("think", None)
            r = _http(f"{base}/api/chat", body, {}, timeout=900)
        else:
            raise
    return _strip_think((r.get("message") or {}).get("content", ""))


def _chat_one(pid: str, messages: list[dict], system: str, temperature: float, max_tokens: int,
              json_mode: bool, images: list[str] | None = None, mime: str = "image/png") -> str:
    prov, key, model, base = _cfg(pid)
    if prov.pid == "builtin":
        from . import localai
        localai.ensure_running()
        return _chat_ollama(base, model, messages, system, temperature, json_mode, max_tokens, images)
    if prov.needs_key and not key:
        raise UserError("ИИ ещё не настроен: открой ⚙ Настройки и вставь ключ "
                        f"({prov.title}). Ключ берётся здесь: {prov.key_url}")
    if prov.kind == "ollama":
        return _chat_ollama(base, model, messages, system, temperature, json_mode, max_tokens, images)
    if prov.kind == "gemini":
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in messages]
        if images:
            contents[-1]["parts"] = [{"inline_data": {"mime_type": mime, "data": b}} for b in images] + contents[-1]["parts"]
        gen: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if json_mode:
            gen["responseMimeType"] = "application/json"
        body: dict[str, Any] = {"contents": contents, "generationConfig": gen}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        r = _http(f"{base}/models/{model}:generateContent", body, {"x-goog-api-key": key})
        try:
            parts = r["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except Exception:
            raise UserError("ИИ вернул пустой ответ: " + json.dumps(r, ensure_ascii=False)[:300])
    if prov.kind == "anthropic":
        msgs = [dict(m) for m in messages]
        if images:
            msgs[-1]["content"] = [{"type": "image", "source": {"type": "base64", "media_type": mime, "data": b}}
                                   for b in images] + [{"type": "text", "text": msgs[-1]["content"]}]
        body = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "messages": msgs}
        if system:
            body["system"] = system
        r = _http(f"{base}/messages", body, {"x-api-key": key, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
    # OpenAI-совместимые
    msgs = ([{"role": "system", "content": system}] if system else []) + [dict(m) for m in messages]
    if images:
        msgs[-1]["content"] = [{"type": "text", "text": msgs[-1]["content"]}] + \
            [{"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b}"}} for b in images]
    body = {"model": model, "messages": msgs, "temperature": temperature}
    if json_mode and prov.pid in ("openai", "deepseek"):
        body["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    r = _http(f"{base}/chat/completions", body, headers)
    try:
        return _strip_think(r["choices"][0]["message"]["content"] or "")
    except Exception:
        raise UserError("ИИ вернул непонятный ответ: " + json.dumps(r, ensure_ascii=False)[:300])


last_used = {"pid": ""}


def chat(messages: list[dict], system: str = "", temperature: float = 0.3, pid: str | None = None,
         max_tokens: int = 8192, json_mode: bool = False, images: list[str] | None = None,
         mime: str = "image/png", fallback: bool = True) -> str:
    """messages: [{"role": "user"|"assistant", "content": str}].
    Если выбран облачный ИИ и он недоступен (нет интернета, страна, сбой) — отвечает встроенный."""
    from . import localai
    pid = pid or current_pid()
    order = [pid]
    if fallback and pid != "builtin" and localai.has_bundled() and get_setting("ai_fallback_builtin", True):
        order.append("builtin")
    last_err: Exception | None = None
    for i, one in enumerate(order):
        try:
            out = _chat_one(one, messages, system, temperature, max_tokens, json_mode, images, mime)
            last_used["pid"] = one
            return out
        except _Unreachable as e:
            last_err = e
            continue
        except UserError as e:
            # ключ не подошёл, лимит, страна — тоже повод попробовать встроенный
            if i + 1 < len(order) and any(w in str(e) for w in ("ключ", "лимит", "Ошибка ИИ 5", "403", "400")):
                last_err = e
                continue
            raise
    raise last_err or UserError("ИИ не ответил.")


def list_models(pid: str, key: str, base: str = "") -> list[str]:
    prov = PROVIDERS[pid]
    base = (base or prov.base_url).rstrip("/")
    if prov.kind == "gemini":
        r = _http(f"{base}/models?pageSize=200", None, {"x-goog-api-key": key})
        return sorted(m["name"].split("/", 1)[-1] for m in r.get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", []))
    if prov.kind == "ollama":
        r = _http(f"{base}/api/tags", None, {})
        return sorted(m["name"] for m in r.get("models", []))
    if prov.kind == "anthropic":
        r = _http(f"{base}/models?limit=100", None, {"x-api-key": key, "anthropic-version": "2023-06-01"})
        return [m["id"] for m in r.get("data", [])]
    r = _http(f"{base}/models", None, {"Authorization": f"Bearer {key}"} if key else {})
    return sorted(m["id"] for m in r.get("data", []))


def extract_json(text: str) -> Any:
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    start = min([i for i in (t.find("{"), t.find("[")) if i != -1], default=-1)
    if start == -1:
        raise UserError("ИИ ответил не по делу:\n" + text[:400])
    end = max(t.rfind("}"), t.rfind("]"))
    return json.loads(t[start:end + 1])


def ask_json(system: str, user: str) -> Any:
    out = chat([{"role": "user", "content": user}], system=system, temperature=0.1, json_mode=True)
    try:
        return extract_json(out)
    except (json.JSONDecodeError, UserError):
        out = chat([{"role": "user", "content": user},
                    {"role": "assistant", "content": out},
                    {"role": "user", "content": "Ответ должен быть строго одним JSON без пояснений. Повтори."}],
                   system=system, temperature=0, json_mode=True)
        return extract_json(out)


# ---------------------------------------------------------------- ИИ для окна инструмента

def _files_desc(files: list[str]) -> str:
    if not files:
        return "(файлов нет)"
    lines = []
    for i, f in enumerate(files[:40], 1):
        p = Path(f)
        extra = ""
        if p.suffix.lower() == ".pdf":
            try:
                import pymupdf
                with pymupdf.open(f) as d:
                    extra = f", {d.page_count} стр." + (", с паролем" if d.needs_pass else "")
            except Exception:
                pass
        lines.append(f"{i}. {p.name}{extra}")
    if len(files) > 40:
        lines.append(f"… и ещё {len(files) - 40}")
    return "\n".join(lines)


SYSTEM_TOOL = """Ты ИИ-помощник внутри программы Office Studio (Windows, русский интерфейс).
Пользователь открыл окно инструмента и пишет просьбу обычными словами. Твоя задача — выставить параметры инструмента.
Отвечай ТОЛЬКО одним JSON-объектом:
{"params": {...только нужные ключи...}, "order": [номера файлов в нужном порядке, необязательно],
 "run": true, "say": "одно короткое предложение по-русски, что сделаешь"}
Если просьба не подходит этому инструменту, но подходит другому из списка, верни {"switch_tool": "<id>", "say": "..."}.
Если просьба — просто вопрос, верни {"answer": "ответ по-русски"}.
Страницы пиши как "1-3,5", "8-", "чётные". Пароли бери только из просьбы, не выдумывай."""


def plan_for_tool(tool: Tool, files: list[str], request: str, current: dict) -> dict:
    if is_local():
        from . import router
        pool = router.shortlist_catalog(request, files, 8)
    else:
        pool = list(TOOLS.values())
    others = "\n".join(f"{t.tid}: {t.title}" for t in pool if t.tid != tool.tid)
    user = (f"Инструмент: {tool.tid} — {tool.title}\nОписание: {tool.desc}\n"
            f"Параметры:\n{tool.schema_text()}\nТекущие значения: {json.dumps(current, ensure_ascii=False)}\n"
            f"Файлы:\n{_files_desc(files)}\n\nДругие инструменты:\n{others}\n\nПросьба пользователя: {request}")
    res = ask_json(SYSTEM_TOOL, user)
    if not isinstance(res, dict):
        raise UserError("ИИ ответил не тем форматом.")
    if isinstance(res.get("params"), dict):
        known = {p.key for p in tool.params}
        raw = dict(res["params"])
        if "new_password" in known and raw.get("password") and not raw.get("new_password") and not current.get("new_password"):
            raw["new_password"] = raw.pop("password")
        res["params"] = {k: v for k, v in raw.items() if k in known}
        from . import router
        for k, v in router.guess_params(tool, request).items():
            res["params"].setdefault(k, v)
        res["params"].update(router.strength_params(tool, request))
    if res.get("switch_tool") and res["switch_tool"] not in TOOLS:
        res.pop("switch_tool")
    return res


# ---------------------------------------------------------------- ИИ главного меню: цепочки

SYSTEM_PLAN = """Ты ИИ-помощник программы Office Studio. Пользователь бросил файлы (или нет) и пишет, что сделать.
Выбери инструменты программы и выставь их параметры. Отвечай ТОЛЬКО одним JSON:
{"steps": [{"tool": "<id>", "params": {...}, "files": "input" | "prev" | "all"}], "say": "коротко по-русски, что сделаешь"}
files: "input" — исходные файлы пользователя, "prev" — результаты прошлого шага, "all" — исходные + все результаты.
Правила:
- id инструмента бери ТОЛЬКО из списка. Ключи params — только из параметров этого инструмента, значения choice — только из вариантов.
- Обычно хватает одного шага. Несколько шагов — только если просьба явно про несколько действий подряд.
- Просьба про смысл текста (пересказать, перевести, исправить, ответить на вопрос по файлу, написать письмо или текст)
  — инструмент "ai_text" с params {"instruction": "...", "output": "Word"|"TXT"|"Только показать"}.
- Открыть файл, чтобы править самому, — "word_editor" (Word, текст) или "sheet_editor" (таблицы), "pdf_editor" (PDF), "slides_editor".
- Если нужного инструмента нет, верни {"answer": "честно скажи, что этого пока нет"}. Если это просто вопрос — {"answer": "..."}.
- Пароли и тексты бери только из просьбы, не выдумывай.
Примеры:
Просьба: «переведи в пдф» (файлы: a.docx) → {"steps":[{"tool":"office_to_pdf","params":{},"files":"input"}],"say":"Перевожу Word в PDF."}
Просьба: «склей, сожми и поставь пароль 2580» (файлы: 1.pdf, 2.pdf) → {"steps":[{"tool":"pdf_merge","params":{},"files":"input"},
{"tool":"pdf_compress","params":{},"files":"prev"},{"tool":"pdf_protect","params":{"password":"2580"},"files":"prev"}],
"say":"Склеиваю, сжимаю и ставлю пароль."}
Просьба: «перескажи кратко» (файлы: договор.docx) → {"steps":[{"tool":"ai_text","params":{"instruction":"Кратко перескажи документ","output":"Только показать"},"files":"input"}],"say":"Пересказываю."}"""


def _catalog(tools) -> str:
    lines = []
    for t in tools:
        lines.append(f"- {t.tid}: {t.title}. {t.desc} Принимает: {t.inputs}. Параметры: "
                     + ("; ".join(f"{p.key}={p.kind}{('[' + '|'.join(p.choices) + ']') if p.choices else ''}"
                                  for p in t.params) or "нет"))
    return "\n".join(lines)


def _clean_plan(res: Any) -> dict:
    """Проверяет план: только существующие инструменты, параметры приводятся к допустимым значениям."""
    from .core import coerce_params
    if not isinstance(res, dict):
        raise UserError("ИИ ответил не тем форматом.")
    if res.get("answer") and not res.get("steps"):
        return {"answer": str(res["answer"])}
    steps = []
    for st in res.get("steps") or []:
        if not isinstance(st, dict) or st.get("tool") not in TOOLS:
            continue
        t = TOOLS[st["tool"]]
        raw = dict(st.get("params")) if isinstance(st.get("params"), dict) else {}
        known = {p.key for p in t.params}
        # «поставь пароль» — это новый пароль, а не пароль от уже защищённого файла
        if "new_password" in known and raw.get("password") and not raw.get("new_password"):
            raw["new_password"] = raw.pop("password")
        params = coerce_params(t, {k: v for k, v in raw.items() if k in known})
        params = {k: v for k, v in params.items() if k in raw}
        steps.append({"tool": t.tid, "params": params,
                      "files": st.get("files") if st.get("files") in ("input", "prev", "all") else
                      ("input" if not steps else "prev")})
    return {"steps": steps, "say": str(res.get("say", "")), "answer": str(res.get("answer", "") or "")}


def plan_chain(files: list[str], request: str, unbuilt: str) -> dict:
    from . import router
    local = is_local()
    tools = router.shortlist_catalog(request, files, 12) if local else list(TOOLS.values())
    user = (f"Инструменты:\n{_catalog(tools)}\n\nПока не готово (будет позже): {unbuilt}\n\n"
            f"Файлы пользователя:\n{_files_desc(files)}\n\nПросьба: {request}")
    try:
        res = _clean_plan(ask_json(SYSTEM_PLAN, user))
    except UserError:
        res = {"steps": []}
    # то, что точно понятно из слов (пароль, страницы, угол), добавляем сами, если ИИ это пропустил
    for st in res.get("steps") or []:
        for k, v in router.guess_params(TOOLS[st["tool"]], request).items():
            st["params"].setdefault(k, v)
        st["params"].update(router.strength_params(TOOLS[st["tool"]], request))
    if not res.get("steps") and not res.get("answer"):
        # ИИ не справился — подбираем инструмент сами по словам
        score, t = router.best(request, files)
        if t is None:
            raise UserError("Не понял, какая функция нужна. Скажи иначе или выбери плитку.")
        res = {"steps": [{"tool": t.tid, "params": router.guess_params(t, request), "files": "input"}],
               "say": f"Открываю «{t.title}»."}
    return res


def vision(image_bytes: bytes, prompt: str, mime: str = "image/png", pid: str | None = None) -> str:
    """Отправляет картинку ИИ (распознать текст, описать, найти данные). Встроенный ИИ тоже видит картинки."""
    import base64
    b64 = base64.b64encode(image_bytes).decode()
    return chat([{"role": "user", "content": prompt}], temperature=0.1, pid=pid, images=[b64], mime=mime)
