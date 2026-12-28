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
    Provider("ollama", "Локально: Ollama (без интернета)", "openai", "http://localhost:11434/v1", "qwen2.5:7b",
             needs_key=False, key_url="https://ollama.com/download"),
    Provider("lmstudio", "Локально: LM Studio", "openai", "http://localhost:1234/v1", "local-model",
             needs_key=False, key_url="https://lmstudio.ai"),
    Provider("custom", "Другой OpenAI-совместимый", "openai", "https://", "", needs_key=True),
]}


def _cfg(pid: str | None = None) -> tuple[Provider, str, str, str]:
    pid = pid or get_setting("ai_provider", "gemini")
    prov = PROVIDERS.get(pid, PROVIDERS["gemini"])
    key = (get_setting("ai_keys", {}) or {}).get(prov.pid, "")
    model = (get_setting("ai_models", {}) or {}).get(prov.pid, "") or prov.default_model
    base = (get_setting("ai_base_urls", {}) or {}).get(prov.pid, "") or prov.base_url
    return prov, key, model, base.rstrip("/")


def is_configured() -> bool:
    prov, key, model, base = _cfg()
    return bool(model) and (bool(key) or not prov.needs_key)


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
        raise UserError(f"Ошибка ИИ {e.code}: {detail}")
    except urllib.error.URLError as e:
        raise UserError(f"Не могу связаться с ИИ ({e.reason}). Проверь интернет или адрес в Настройках.")


def chat(messages: list[dict], system: str = "", temperature: float = 0.3, pid: str | None = None,
         max_tokens: int = 8192) -> str:
    """messages: [{"role": "user"|"assistant", "content": str}]"""
    prov, key, model, base = _cfg(pid)
    if prov.needs_key and not key:
        raise UserError("ИИ ещё не настроен: открой ⚙ Настройки и вставь ключ "
                        f"({prov.title}). Ключ берётся здесь: {prov.key_url}")
    if prov.kind == "gemini":
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in messages]
        body: dict[str, Any] = {"contents": contents,
                                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        r = _http(f"{base}/models/{model}:generateContent", body, {"x-goog-api-key": key})
        try:
            parts = r["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except Exception:
            raise UserError("ИИ вернул пустой ответ: " + json.dumps(r, ensure_ascii=False)[:300])
    if prov.kind == "anthropic":
        body = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "messages": messages}
        if system:
            body["system"] = system
        r = _http(f"{base}/messages", body, {"x-api-key": key, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
    # OpenAI-совместимые
    msgs = ([{"role": "system", "content": system}] if system else []) + messages
    body = {"model": model, "messages": msgs, "temperature": temperature}
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    r = _http(f"{base}/chat/completions", body, headers)
    try:
        return r["choices"][0]["message"]["content"] or ""
    except Exception:
        raise UserError("ИИ вернул непонятный ответ: " + json.dumps(r, ensure_ascii=False)[:300])


def list_models(pid: str, key: str, base: str = "") -> list[str]:
    prov = PROVIDERS[pid]
    base = (base or prov.base_url).rstrip("/")
    if prov.kind == "gemini":
        r = _http(f"{base}/models?pageSize=200", None, {"x-goog-api-key": key})
        return sorted(m["name"].split("/", 1)[-1] for m in r.get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", []))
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
    out = chat([{"role": "user", "content": user}], system=system, temperature=0.1)
    try:
        return extract_json(out)
    except json.JSONDecodeError:
        out = chat([{"role": "user", "content": user},
                    {"role": "assistant", "content": out},
                    {"role": "user", "content": "Ответ должен быть строго одним JSON без пояснений. Повтори."}],
                   system=system, temperature=0)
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
    others = "\n".join(f"{t.tid}: {t.title}" for t in TOOLS.values() if t.tid != tool.tid)
    user = (f"Инструмент: {tool.tid} — {tool.title}\nОписание: {tool.desc}\n"
            f"Параметры:\n{tool.schema_text()}\nТекущие значения: {json.dumps(current, ensure_ascii=False)}\n"
            f"Файлы:\n{_files_desc(files)}\n\nДругие инструменты:\n{others}\n\nПросьба пользователя: {request}")
    res = ask_json(SYSTEM_TOOL, user)
    if not isinstance(res, dict):
        raise UserError("ИИ ответил не тем форматом.")
    return res


# ---------------------------------------------------------------- ИИ главного меню: цепочки

SYSTEM_PLAN = """Ты ИИ-помощник программы Office Studio. Пользователь бросил файлы (или нет) и пишет, что сделать.
Составь план из инструментов программы. Отвечай ТОЛЬКО одним JSON:
{"steps": [{"tool": "<id>", "params": {...}, "files": "input" | "prev" | "all"}], "say": "коротко по-русски, что сделаешь"}
files: "input" — исходные файлы пользователя, "prev" — результаты прошлого шага, "all" — исходные + все результаты.
Если просьба про текст документа (пересказать, перевести, исправить, ответить на вопрос по файлу, написать письмо),
используй инструмент "ai_text" с params {"instruction": "...", "output": "Word"|"TXT"|"Только показать"}.
Если нужного инструмента нет, верни {"answer": "честно скажи, что этого пока нет и в каком этапе появится"}.
Если это просто вопрос, верни {"answer": "..."}. Пароли не выдумывай."""


def plan_chain(files: list[str], request: str, unbuilt: str) -> dict:
    catalog = []
    for t in TOOLS.values():
        catalog.append(f"- {t.tid}: {t.title}. {t.desc} Принимает: {t.inputs}. Параметры: "
                       + "; ".join(f"{p.key}={p.kind}{('[' + '|'.join(p.choices) + ']') if p.choices else ''}"
                                   for p in t.params))
    user = (f"Инструменты:\n" + "\n".join(catalog) + f"\n\nПока не готово (будет позже): {unbuilt}\n\n"
            f"Файлы пользователя:\n{_files_desc(files)}\n\nПросьба: {request}")
    res = ask_json(SYSTEM_PLAN, user)
    if not isinstance(res, dict):
        raise UserError("ИИ ответил не тем форматом.")
    return res
