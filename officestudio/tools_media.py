"""Этап 5: медиа-конвертер (видео, аудио, GIF, сжатие, обрезка), расшифровка речи и озвучка текста."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .core import Param, RunContext, Tool, UserError, register_tool, unique_path

VIDEO_IN = ".mp4 .mov .avi .mkv .wmv .webm .m4v .flv .3gp .mts .ts .mpg .mpeg .gif"
AUDIO_IN = ".mp3 .wav .m4a .aac .ogg .opus .flac .wma .amr .aiff .mka"
MEDIA_IN = VIDEO_IN + " " + AUDIO_IN
NOWIN = 0x08000000 if sys.platform == "win32" else 0


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        import shutil
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
    raise UserError("Не найден видеодвижок (ffmpeg) в папке программы. Переустанови Office Studio.")


def probe(path: str) -> dict:
    """Длительность, размер кадра, есть ли звук и видео — из вывода ffmpeg."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", path], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=NOWIN)
    err = r.stderr
    info = {"duration": 0.0, "width": 0, "height": 0, "video": False, "audio": False}
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for line in err.splitlines():
        if "Stream #" in line and "Video:" in line and "attached pic" not in line:
            info["video"] = True
            m = re.search(r", (\d{2,5})x(\d{2,5})", line)
            if m:
                info["width"], info["height"] = int(m.group(1)), int(m.group(2))
        if "Stream #" in line and "Audio:" in line:
            info["audio"] = True
    return info


def run_ff(args: list[str], ctx: RunContext, duration: float, i: int = 0, n: int = 1) -> None:
    """Запуск ffmpeg с прогрессом и остановкой по кнопке «Стоп»."""
    cmd = [ffmpeg(), "-hide_banner", "-y", "-nostdin", "-progress", "pipe:1", "-loglevel", "error"] + args
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                         errors="replace", creationflags=NOWIN)
    total = max(1, int(duration * 1000))
    try:
        for line in p.stdout:
            if ctx.cancel_event.is_set():
                p.kill()
                raise UserError("Остановлено.")
            if line.startswith("out_time_ms="):
                try:
                    done = int(line.split("=")[1]) // 1000
                    ctx.progress(i * 1000 + min(999, done * 1000 // total), n * 1000)
                except ValueError:
                    pass
        p.wait()
    finally:
        if p.poll() is None:
            p.kill()
    if p.returncode != 0:
        err = (p.stderr.read() or "").strip().splitlines()
        raise UserError("Не получилось обработать файл: " + (err[-1] if err else "ошибка видеодвижка"))


def _ts(s: str) -> float | None:
    """«1:30», «90», «00:01:30.5» → секунды."""
    s = (s or "").strip().replace(",", ".")
    if not s:
        return None
    parts = s.split(":")
    try:
        v = 0.0
        for p in parts:
            v = v * 60 + float(p)
        return v
    except ValueError:
        raise UserError(f"Не понял время «{s}». Пиши как 1:30 или 90.")


# ============================================================== конвертер

VFORMATS = ["MP4 (для всего)", "GIF (анимация)", "WEBM", "MOV", "AVI", "MP3 (только звук)", "WAV (только звук)"]
AFORMATS = ["MP3", "WAV", "M4A", "OGG", "FLAC"]
QUAL = {"Высокое": (20, "192k"), "Обычное": (24, "160k"), "Экономное": (28, "128k")}


def run_media_convert(ctx: RunContext) -> list[str]:
    fmt = ctx.p("format", "MP4 (для всего)")
    crf, abr = QUAL.get(ctx.p("quality", "Обычное"), (24, "160k"))
    height = {"Как было": 0, "1080p": 1080, "720p": 720, "480p": 480}.get(ctx.p("size", "Как было"), 0)
    outs = []
    for i, f in enumerate(ctx.files):
        info = probe(f)
        ext = {"GIF (анимация)": ".gif", "WEBM": ".webm", "MOV": ".mov", "AVI": ".avi", "MP3 (только звук)": ".mp3",
               "WAV (только звук)": ".wav"}.get(fmt, ".mp4")
        if fmt in AFORMATS:
            ext = "." + fmt.lower()
        dst = ctx.out_path(f, "", ext)
        if dst.resolve() == Path(f).resolve() or Path(f).suffix.lower() == ext:
            dst = ctx.out_path(f, " (новый)", ext)
        args = ["-i", f]
        vf = []
        if height and info["height"] > height:
            vf.append(f"scale=-2:{height}")
        if ext == ".gif":
            fps = int(ctx.p("gif_fps", 12))
            w = int(ctx.p("gif_width", 480))
            args += ["-vf", f"fps={fps},scale={w}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];"
                            f"[b][p]paletteuse=dither=bayer", "-loop", "0"]
        elif ext in (".mp3", ".wav", ".m4a", ".ogg", ".flac"):
            if not info["audio"]:
                raise UserError(f"{Path(f).name}: в файле нет звука.")
            codec = {".mp3": ["-c:a", "libmp3lame", "-b:a", abr], ".wav": ["-c:a", "pcm_s16le"],
                     ".m4a": ["-c:a", "aac", "-b:a", abr], ".ogg": ["-c:a", "libvorbis", "-q:a", "5"],
                     ".flac": ["-c:a", "flac"]}[ext]
            args += ["-vn"] + codec
        elif ext == ".webm":
            args += (["-vf", ",".join(vf)] if vf else []) + ["-c:v", "libvpx-vp9", "-crf", str(crf + 8), "-b:v", "0",
                                                             "-c:a", "libopus", "-b:a", "128k"]
        else:
            args += (["-vf", ",".join(vf + ["format=yuv420p"])]) + ["-c:v", "libx264", "-preset", "medium",
                                                                     "-crf", str(crf), "-c:a", "aac", "-b:a", abr]
            if ext == ".mp4":
                args += ["-movflags", "+faststart"]
        run_ff(args + [str(dst)], ctx, info["duration"], i, len(ctx.files))
        ctx.log(f"✔ {Path(f).name} → {dst.name} ({dst.stat().st_size / 1048576:.1f} МБ)")
        outs.append(str(dst))
    return outs


register_tool(Tool("media_convert", "media", "Видео и аудио: другой формат",
                   "Любое видео в MP4 (открывается везде), GIF, WEBM; звук в MP3, WAV, M4A. Можно уменьшить до 720p.",
                   run_media_convert, inputs=MEDIA_IN,
                   params=[Param("format", "В какой формат", "choice", "MP4 (для всего)", VFORMATS + AFORMATS),
                           Param("quality", "Качество", "choice", "Обычное", list(QUAL)),
                           Param("size", "Размер кадра", "choice", "Как было", ["Как было", "1080p", "720p", "480p"]),
                           Param("gif_width", "Ширина GIF, px", "int", 480),
                           Param("gif_fps", "Кадров в секунду для GIF", "int", 12)],
                   emoji="🎬", keywords="видео mp4 gif mov avi конвертировать формат аудио mp3 wav"))


def run_extract_audio(ctx: RunContext) -> list[str]:
    fmt = ctx.p("format", "MP3")
    ext = "." + fmt.lower()
    outs = []
    for i, f in enumerate(ctx.files):
        info = probe(f)
        if not info["audio"]:
            ctx.log(f"✖ {Path(f).name}: в видео нет звука.")
            continue
        dst = ctx.out_path(f, " (звук)", ext)
        codec = {".mp3": ["-c:a", "libmp3lame", "-b:a", "192k"], ".wav": ["-c:a", "pcm_s16le"],
                 ".m4a": ["-c:a", "aac", "-b:a", "192k"]}[ext]
        run_ff(["-i", f, "-vn"] + codec + [str(dst)], ctx, info["duration"], i, len(ctx.files))
        ctx.log(f"✔ {dst.name}")
        outs.append(str(dst))
    return outs


register_tool(Tool("media_audio", "media", "Звук из видео",
                   "Вытаскивает звук из видео в MP3, WAV или M4A: музыку, лекцию, голосовое.",
                   run_extract_audio, inputs=VIDEO_IN,
                   params=[Param("format", "Формат", "choice", "MP3", ["MP3", "WAV", "M4A"])],
                   emoji="🎵", keywords="звук из видео вытащить музыку аудио mp3 из mp4"))


def run_media_compress(ctx: RunContext) -> list[str]:
    target = float(ctx.p("target_mb", 25))
    outs = []
    for i, f in enumerate(ctx.files):
        info = probe(f)
        dur = max(1.0, info["duration"])
        size_mb = Path(f).stat().st_size / 1048576
        if not info["video"]:
            dst = ctx.out_path(f, " (сжато)", ".mp3")
            kbps = max(48, min(192, int(target * 8192 / dur) - 8))
            run_ff(["-i", f, "-vn", "-c:a", "libmp3lame", "-b:a", f"{kbps}k", str(dst)], ctx, dur, i, len(ctx.files))
        else:
            dst = ctx.out_path(f, " (сжато)", ".mp4")
            total_kbps = target * 8192 / dur * 0.95
            a_kbps = 96 if info["audio"] else 0
            v_kbps = max(150, int(total_kbps - a_kbps))
            h = info["height"]
            # маленький битрейт на большом кадре даёт «кашу» — уменьшаем кадр
            if v_kbps < 600 and h > 480:
                h = 480
            elif v_kbps < 1500 and h > 720:
                h = 720
            vf = ["-vf", f"scale=-2:{h},format=yuv420p"] if h and h != info["height"] else ["-vf", "format=yuv420p"]
            audio = ["-c:a", "aac", "-b:a", f"{a_kbps}k"] if info["audio"] else ["-an"]
            run_ff(["-i", f] + vf + ["-c:v", "libx264", "-preset", "medium", "-b:v", f"{v_kbps}k",
                                     "-maxrate", f"{int(v_kbps * 1.5)}k", "-bufsize", f"{v_kbps * 2}k"] + audio +
                   ["-movflags", "+faststart", str(dst)], ctx, dur, i, len(ctx.files))
        new = dst.stat().st_size / 1048576
        if new >= size_mb:
            dst.unlink()
            ctx.log(f"• {Path(f).name}: уже {size_mb:.1f} МБ, меньше не сделать без потери качества — оставил как есть.")
            continue
        ctx.log(f"✔ {Path(f).name}: {size_mb:.1f} МБ → {new:.1f} МБ")
        outs.append(str(dst))
    return outs


register_tool(Tool("media_compress", "media", "Сжать видео",
                   "Уменьшает видео до нужного размера, например до 25 МБ для почты или 50 МБ для мессенджера.",
                   run_media_compress, inputs=MEDIA_IN,
                   params=[Param("target_mb", "Нужный размер, МБ", "float", 25.0)],
                   emoji="📉", keywords="сжать видео уменьшить размер для почты телеграм ватсап"))


def run_media_trim(ctx: RunContext) -> list[str]:
    start = _ts(ctx.p("start", "")) or 0.0
    end = _ts(ctx.p("end", ""))
    outs = []
    for i, f in enumerate(ctx.files):
        info = probe(f)
        stop = end if end else info["duration"]
        if stop <= start:
            raise UserError("Конец должен быть позже начала.")
        dst = ctx.out_path(f, " (кусок)", Path(f).suffix.lower() if Path(f).suffix.lower() != ".gif" else ".mp4")
        fast = ctx.p("fast", False)
        args = ["-ss", f"{start:.3f}", "-i", f, "-t", f"{stop - start:.3f}"]
        args += ["-c", "copy"] if fast else (["-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "aac",
                                              "-b:a", "192k"] if info["video"] else [])
        run_ff(args + [str(dst)], ctx, stop - start, i, len(ctx.files))
        ctx.log(f"✔ {dst.name}: с {start:.1f} по {stop:.1f} с")
        outs.append(str(dst))
    return outs


register_tool(Tool("media_trim", "media", "Обрезать видео или аудио",
                   "Вырезает кусок по времени: начало и конец как 1:30 или 90 (секунды).",
                   run_media_trim, inputs=MEDIA_IN,
                   params=[Param("start", "Начало (мин:сек)", "text", "0:00"),
                           Param("end", "Конец (пусто — до конца)", "text", ""),
                           Param("fast", "Быстро, без перекодирования (резы могут сдвинуться на 1–2 с)", "bool", False)],
                   emoji="✂", keywords="обрезать видео вырезать кусок фрагмент аудио время"))


# ============================================================== речь в текст

def transcribe(path: str, ctx: RunContext) -> list[dict]:
    """Распознаёт речь без интернета. Возвращает фразы: [{"start", "end", "text"}]."""
    from .voice import _get_model, model_dir
    if model_dir() is None:
        raise UserError("Модель распознавания речи не найдена в папке программы.")
    import vosk
    info = probe(path)
    if not info["audio"]:
        raise UserError(f"{Path(path).name}: в файле нет звука.")
    rec = vosk.KaldiRecognizer(_get_model(), 16000)
    rec.SetWords(True)
    p = subprocess.Popen([ffmpeg(), "-loglevel", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         stdout=subprocess.PIPE, creationflags=NOWIN)
    words: list[dict] = []
    done = 0
    total = max(1, int(info["duration"] * 32000))
    try:
        while True:
            if ctx.cancel_event.is_set():
                p.kill()
                raise UserError("Остановлено.")
            data = p.stdout.read(32000)
            if not data:
                break
            done += len(data)
            ctx.progress(min(done, total - 1), total)
            if rec.AcceptWaveform(data):
                words += json.loads(rec.Result()).get("result", [])
        words += json.loads(rec.FinalResult()).get("result", [])
    finally:
        if p.poll() is None:
            p.kill()
    # слова → фразы: пауза больше 0,7 с или фраза длиннее 7 с
    phrases, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] > 0.7 or w["end"] - cur[0]["start"] > 7):
            phrases.append(cur)
            cur = []
        cur.append(w)
    if cur:
        phrases.append(cur)
    return [{"start": ph[0]["start"], "end": ph[-1]["end"], "text": " ".join(x["word"] for x in ph)} for ph in phrases]


def _srt_time(s: float) -> str:
    h, rem = divmod(int(s * 1000), 3600000)
    m, rem = divmod(rem, 60000)
    sec, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def _sentences(phrases: list[dict]) -> str:
    """Склеиваем фразы в абзацы с заглавными буквами и точками — читать проще."""
    out, para = [], []
    for ph in phrases:
        t = ph["text"].strip()
        if not t:
            continue
        para.append(t[:1].upper() + t[1:] + ".")
        if len(para) >= 4:
            out.append(" ".join(para))
            para = []
    if para:
        out.append(" ".join(para))
    return "\n\n".join(out)


def run_transcribe(ctx: RunContext) -> list[str]:
    out_kind = ctx.p("output", "Word")
    outs = []
    for f in ctx.files:
        ctx.log(f"🎧 Слушаю {Path(f).name}… (без интернета; час записи — около 10–20 минут)")
        ph = transcribe(f, ctx)
        if not ph:
            ctx.log("Речи не нашлось.")
            continue
        text = _sentences(ph)
        if ctx.p("ai_fix", False):
            from . import ai
            if ai.is_configured():
                ctx.log("✨ ИИ расставляет знаки препинания…")
                fixed = []
                for chunk in re.split(r"\n\n", text):
                    fixed.append(ai.chat([{"role": "user", "content": chunk}],
                                         system="Это расшифровка речи без знаков препинания. Расставь знаки "
                                                "препинания и заглавные буквы, исправь явные ошибки распознавания. "
                                                "Не меняй смысл, не добавляй ничего. Выдай только текст.",
                                         max_tokens=2000).strip())
                text = "\n\n".join(fixed)
        if out_kind == "Субтитры SRT":
            dst = ctx.out_path(f, "", ".srt")
            dst.write_text("\n".join(f"{i}\n{_srt_time(p_['start'])} --> {_srt_time(p_['end'])}\n{p_['text']}\n"
                                     for i, p_ in enumerate(ph, 1)), "utf-8")
        elif out_kind == "Текст TXT":
            dst = ctx.out_path(f, " (текст)", ".txt")
            dst.write_text(text, "utf-8")
        else:
            from docx import Document
            doc = Document()
            doc.add_heading(Path(f).stem, 1)
            for para in text.split("\n\n"):
                doc.add_paragraph(para)
            dst = ctx.out_path(f, " (текст)", ".docx")
            doc.save(dst)
        ctx.log(f"✔ {dst.name}: фраз {len(ph)}, слов {sum(len(p_['text'].split()) for p_ in ph)}")
        outs.append(str(dst))
    return outs


register_tool(Tool("audio_transcribe", "aitext", "Расшифровать аудио и видео",
                   "Голосовые, лекции, совещания, видео → текст в Word или субтитры SRT. Без интернета, русская речь.",
                   run_transcribe, inputs=MEDIA_IN,
                   params=[Param("output", "Что получить", "choice", "Word", ["Word", "Текст TXT", "Субтитры SRT"]),
                           Param("ai_fix", "ИИ расставит знаки препинания (дольше)", "bool", False)],
                   emoji="🎙", keywords="расшифровать аудио речь в текст голосовое транскрибация совещание лекция"))


def run_subtitles(ctx: RunContext) -> list[str]:
    outs = []
    for i, f in enumerate(ctx.files):
        info = probe(f)
        srt = ctx.p("srt", "").strip()
        if srt and Path(srt).exists():
            srt_path = Path(srt)
        else:
            ctx.log(f"🎧 Делаю субтитры из речи: {Path(f).name}…")
            ph = transcribe(f, ctx)
            srt_path = ctx.out_path(f, "", ".srt")
            srt_path.write_text("\n".join(f"{k}\n{_srt_time(p_['start'])} --> {_srt_time(p_['end'])}\n{p_['text']}\n"
                                          for k, p_ in enumerate(ph, 1)), "utf-8")
            outs.append(str(srt_path))
        if ctx.p("burn", True) and info["video"]:
            dst = ctx.out_path(f, " (с субтитрами)", ".mp4")
            tmp = Path(tempfile.mkdtemp()) / "s.srt"
            tmp.write_text(srt_path.read_text("utf-8"), "utf-8")
            size = int(ctx.p("font_size", 22))
            style = f"FontName=Arial,FontSize={size},PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1," \
                    f"Outline=2,Shadow=0,MarginV=24"
            flt = "subtitles=" + str(tmp).replace("\\", "/").replace(":", "\\:") + f":force_style='{style}'"
            run_ff(["-i", f, "-vf", flt, "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "copy",
                    str(dst)], ctx, info["duration"], i, len(ctx.files))
            outs.append(str(dst))
            ctx.log(f"✔ {dst.name}")
    return outs


register_tool(Tool("media_subtitles", "media", "Субтитры к видео",
                   "Сам распознаёт речь и делает субтитры SRT, а по желанию вшивает их в видео (как в Reels и Shorts).",
                   run_subtitles, inputs=VIDEO_IN,
                   params=[Param("burn", "Вшить субтитры в видео", "bool", True),
                           Param("font_size", "Размер букв", "int", 22),
                           Param("srt", "Готовый файл SRT (пусто — распознать речь)", "text", "")],
                   emoji="💬", keywords="субтитры srt видео вшить подписи распознать речь"))


# ============================================================== озвучка текста

def voices() -> list[tuple[str, object]]:
    if sys.platform != "win32":
        return []
    try:
        import win32com.client
        sp = win32com.client.Dispatch("SAPI.SpVoice")
        return [(v.GetDescription(), v) for v in sp.GetVoices()]
    except Exception:
        return []


def speak_to_wav(text: str, wav: Path, rate: int = 0, voice_hint: str = "") -> str:
    """Озвучка голосом Windows (без интернета). Возвращает имя голоса."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        sp = win32com.client.Dispatch("SAPI.SpVoice")
        vs = list(sp.GetVoices())
        pick = None
        for v in vs:
            d = v.GetDescription().lower()
            if voice_hint and voice_hint.lower() in d:
                pick = v
                break
        if pick is None:
            pick = next((v for v in vs if re.search(r"russian|русск|irina|pavel|ирина|павел|svetlana|dmitry",
                                                     v.GetDescription(), re.I)), vs[0] if vs else None)
        if pick is not None:
            sp.Voice = pick
        sp.Rate = max(-10, min(10, rate))
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Open(str(wav), 3)
        sp.AudioOutputStream = stream
        sp.Speak(text)
        stream.Close()
        return pick.GetDescription() if pick is not None else "по умолчанию"
    finally:
        pythoncom.CoUninitialize()


def run_tts(ctx: RunContext) -> list[str]:
    if sys.platform != "win32":
        raise UserError("Озвучка работает на Windows (голоса Windows).")
    from .textio import extract_text
    outs = []
    sources = list(ctx.files) or [None]
    for i, f in enumerate(sources):
        text = extract_text(f, None) if f else (ctx.p("text", "") or "")
        text = re.sub(r"--- (Страница|Слайд|Лист) .*? ---", " ", text).strip()
        if not text:
            raise UserError("Нечего озвучивать: добавь файл или впиши текст.")
        tmp = Path(tempfile.mkdtemp()) / "voice.wav"
        name = speak_to_wav(text, tmp, int(ctx.p("rate", 0)), ctx.p("voice", ""))
        if not re.search(r"russian|русск|irina|pavel|ирина|павел|svetlana|dmitry", name, re.I) and \
                re.search(r"[а-яё]", text, re.I):
            ctx.log("⚠ В Windows нет русского голоса. Добавь его: Параметры → Время и язык → Речь → Добавить голоса "
                    "→ Русский.")
        dst = ctx.out_path(f, " (озвучка)", ".mp3", stem=None if f else "Озвучка")
        run_ff(["-i", str(tmp), "-c:a", "libmp3lame", "-b:a", "128k", str(dst)], ctx, 1, i, len(sources))
        ctx.log(f"✔ {dst.name} — голос: {name}")
        outs.append(str(dst))
    return outs


register_tool(Tool("tts", "aitext", "Озвучить текст",
                   "Читает текст или документ вслух голосом Windows и сохраняет в MP3. Без интернета.",
                   run_tts, inputs=".txt .md .docx .doc .odt .rtf .pdf .pptx .html .htm", needs_files=False,
                   params=[Param("text", "Текст (если без файла)", "multiline", ""),
                           Param("rate", "Скорость (-10 медленно … 10 быстро)", "int", 0),
                           Param("voice", "Голос (часть имени, пусто — русский)", "text", "")],
                   emoji="🔊", keywords="озвучить текст в речь голос прочитать вслух mp3 аудиокнига"))
