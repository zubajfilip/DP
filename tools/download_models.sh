#!/usr/bin/env bash
# Stiahne voliteľné lokálne modely do server/models/.
set -euo pipefail
cd "$(dirname "$0")/../server"
mkdir -p models
# Silero VAD (MIT) – https://github.com/snakers4/silero-vad
curl -fL -o models/silero_vad.onnx \
  https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx
# Piper – slovenský hlas sk_SK-lili-medium – https://huggingface.co/rhasspy/piper-voices
base=https://huggingface.co/rhasspy/piper-voices/resolve/main/sk/sk_SK/lili/medium
curl -fL -o models/sk_SK-lili-medium.onnx "$base/sk_SK-lili-medium.onnx"
curl -fL -o models/sk_SK-lili-medium.onnx.json "$base/sk_SK-lili-medium.onnx.json"
# faster-whisper si model stiahne sám pri prvom spustení (do ~/.cache/huggingface).
echo "Hotovo: $(ls models)"
