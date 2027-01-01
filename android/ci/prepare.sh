#!/usr/bin/env bash
# Подготовка тяжёлых файлов, которых нет в git: llama.cpp, модели ИИ, языки OCR, модель речи.
# MODELS=arm   — обе модели Qwen 3.5 (4B и 2B) для телефонов arm64 (выпуск)
# MODELS=x86   — только 2B для эмулятора x86_64 (проверки)
# MODELS=none  — без моделей (быстрая проверка сборки)
set -euo pipefail
cd "$(dirname "$0")/.."
MODELS="${MODELS:-none}"
CACHE="${MODEL_CACHE:-$HOME/.cache/os-models}"
mkdir -p "$CACHE"

LLAMA_TAG=b13876
if [ ! -d app/src/main/cpp/llama.cpp/.git ]; then
  git clone --depth 1 --branch "$LLAMA_TAG" https://github.com/ggml-org/llama.cpp app/src/main/cpp/llama.cpp
fi

fetch() { # url file sha256
  local url="$1" out="$2" sum="$3"
  if [ -f "$out" ] && echo "$sum  $out" | sha256sum -c --quiet 2>/dev/null; then return 0; fi
  echo "Скачиваю $(basename "$out")"
  curl -fL --retry 5 --retry-delay 10 -o "$out.part" "$url"
  echo "$sum  $out.part" | sha256sum -c --quiet
  mv "$out.part" "$out"
}

Q4="$CACHE/Qwen3.5-4B-Q4_K_M.gguf"; Q2="$CACHE/Qwen3.5-2B-Q4_K_M.gguf"
HF=https://huggingface.co/unsloth
rm -rf app/src/main/jniLibs
case "$MODELS" in
  arm)
    fetch "$HF/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf" "$Q4" 00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4
    fetch "$HF/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf" "$Q2" aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223
    mkdir -p app/src/main/jniLibs/arm64-v8a
    ln -f "$Q4" app/src/main/jniLibs/arm64-v8a/libqwen4b.so 2>/dev/null || cp "$Q4" app/src/main/jniLibs/arm64-v8a/libqwen4b.so
    ln -f "$Q2" app/src/main/jniLibs/arm64-v8a/libqwen2b.so 2>/dev/null || cp "$Q2" app/src/main/jniLibs/arm64-v8a/libqwen2b.so
    ;;
  x86)
    fetch "$HF/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf" "$Q2" aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223
    mkdir -p app/src/main/jniLibs/x86_64
    ln -f "$Q2" app/src/main/jniLibs/x86_64/libqwen2b.so 2>/dev/null || cp "$Q2" app/src/main/jniLibs/x86_64/libqwen2b.so
    ;;
esac

# Распознавание текста: русский и английский (быстрые модели Tesseract)
mkdir -p app/src/main/assets/tessdata
for l in rus eng; do
  [ -s "app/src/main/assets/tessdata/$l.traineddata" ] || curl -fL --retry 5 -o "app/src/main/assets/tessdata/$l.traineddata" "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/$l.traineddata"
done

# Распознавание речи: маленькая русская модель Vosk
if [ ! -f app/src/main/assets/vosk-ru/am/final.mdl ]; then
  V=vosk-model-small-ru-0.22
  [ -f "$CACHE/$V.zip" ] || curl -fL --retry 5 -o "$CACHE/$V.zip" "https://alphacephei.com/vosk/models/$V.zip"
  rm -rf /tmp/vosk && mkdir -p /tmp/vosk && unzip -q "$CACHE/$V.zip" -d /tmp/vosk
  rm -rf app/src/main/assets/vosk-ru && mv "/tmp/vosk/$V" app/src/main/assets/vosk-ru
fi
du -sh app/src/main/jniLibs app/src/main/assets 2>/dev/null || true
