"""Does a local speech reader keep a learner's French mistakes, or does it silently correct them?

Computer voices read French with known mistakes; faster-whisper (CPU) writes down what it hears.
uv run --no-project --python 3.12 --with edge-tts --with faster-whisper --with "av<16" python probes/french_dictation_probe.py <out dir>
"""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

import edge_tts
from faster_whisper import WhisperModel

# text with mistakes -> the wrong pieces that must survive in the transcript
TEXTS = {
    "bridge": ("J'ai allé à le pont et j'ai parlé avec la capitaine. Elle attend moi dans le tour.",
               ["j'ai allé", "à le pont", "attend moi", "le tour"]),
    "sword": ("Le marchand a vendu moi une épée pour dix pièces. Je n'ai pas encore payer le péage.",
              ["vendu moi"]),
}
VOICES = {"es": "es-MX-DaliaNeural", "fr": "fr-FR-DeniseNeural"}


async def speak(out: Path) -> None:
    for name, (text, _) in TEXTS.items():
        for tag, voice in VOICES.items():
            await edge_tts.Communicate(text, voice).save(str(out / f"{name}-{tag}.mp3"))


out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
asyncio.run(speak(out))
rows = []
for size in ("small", "large-v3-turbo"):
    model = WhisperModel(size, device="cpu", compute_type="int8")
    for name, (_, wrong) in TEXTS.items():
        for tag in VOICES:
            start = time.perf_counter()
            segments, info = model.transcribe(str(out / f"{name}-{tag}.mp3"), language="fr")
            heard = " ".join(s.text.strip() for s in segments)
            kept = [w for w in wrong if re.search(rf"\b{re.escape(w)}\b", heard.lower().replace("’", "'"))]
            rows.append({"model": size, "text": name, "voice": tag, "audio_s": round(info.duration, 1),
                         "seconds": round(time.perf_counter() - start, 1), "kept": kept,
                         "lost": [w for w in wrong if w not in kept], "heard": heard})
            print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
Path(__file__).with_name("french_dictation_result.json").write_text(
    json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
