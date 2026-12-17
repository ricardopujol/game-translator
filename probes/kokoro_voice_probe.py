"""Make the same French phrases with Kokoro (local voice) and print how long each one takes."""
import pathlib, sys, time, urllib.request
import soundfile as sf
from kokoro_onnx import Kokoro

OUT = pathlib.Path(sys.argv[1])
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
    if not (OUT / f).exists():
        urllib.request.urlretrieve(BASE + f, OUT / f)
k = Kokoro(str(OUT / "kokoro-v1.0.onnx"), str(OUT / "voices-v1.0.bin"))
for name, text in {
    "deal": "Marché conclu.",
    "line": "Baisse la tête, étranger. Le gardien en veut à tous ceux qui ne paient pas le péage.",
}.items():
    t = time.perf_counter()
    x, sr = k.create(text, voice="ff_siwis", speed=1.0, lang="fr-fr")
    sf.write(OUT / f"{name}-kokoro.mp3", x, sr)
    print(name, round(time.perf_counter() - t, 2), "s to make", round(len(x) / sr, 2), "s of audio")
