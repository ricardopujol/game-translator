"""Probe: can a local French phoneme model tell a native voice from a Spanish accent?

Makes the same French phrases with French voices and with Spanish voices that read French
(a stand-in for a Spanish speaker), then prints the phonemes that the model hears.
"""
import asyncio, json, pathlib, sys, time
import edge_tts, numpy as np, soundfile as sf, torch
from scipy.signal import resample_poly
from transformers import AutoModelForCTC, Wav2Vec2Processor

OUT = pathlib.Path(sys.argv[1])
PHRASES = {
    "deal": "Marché conclu",
    "street": "la rue",
    "grudge": "Il lui en veut",
    "line": "Baisse la tête, étranger. Le gardien en veut à tous ceux qui ne paient pas le péage.",
}
VOICES = {
    "fr_denise": "fr-FR-DeniseNeural",
    "fr_henri": "fr-FR-HenriNeural",
    "es_dalia": "es-MX-DaliaNeural",
    "es_lorenzo": "es-CL-LorenzoNeural",
}


async def speak():
    for p, text in PHRASES.items():
        for v, name in VOICES.items():
            f = OUT / f"{p}-{v}.mp3"
            if not f.exists():
                await edge_tts.Communicate(text, name).save(str(f))


asyncio.run(speak())
ID = "Cnam-LMSSC/wav2vec2-french-phonemizer"
proc, model = Wav2Vec2Processor.from_pretrained(ID), AutoModelForCTC.from_pretrained(ID).eval()


def hear(f):
    x, sr = sf.read(f)
    x = x if x.ndim == 1 else x.mean(1)
    x = resample_poly(x, 16000, sr)
    t = time.perf_counter()
    with torch.no_grad():
        logits = model(**proc(x.astype(np.float32), sampling_rate=16000, return_tensors="pt")).logits
    return proc.batch_decode(logits.argmax(-1))[0], time.perf_counter() - t


def dist(a, b):
    d = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, cb in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (ca != cb))
    return d[-1]


rows = []
for p in PHRASES:
    ref = hear(OUT / f"{p}-fr_denise.mp3")[0].replace(" ", "")
    for v in VOICES:
        got, secs = hear(OUT / f"{p}-{v}.mp3")
        g = got.replace(" ", "")
        rows.append(dict(phrase=p, voice=v, heard=got, match=round(100 * (1 - dist(ref, g) / max(len(ref), len(g), 1))), secs=round(secs, 2)))
(OUT / "result.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
