"""French speech: the online voices Denise and Henri, with the local Kokoro voice as backup. Each sound is kept."""
import asyncio
import hashlib
import json
import threading
import urllib.request
from functools import cache

import edge_tts

from .store import HOME, SOUNDS

VOICES = {"Denise": "fr-FR-DeniseNeural", "Henri": "fr-FR-HenriNeural"}
KOKORO = HOME / "kokoro"
_KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
_KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
_lock = threading.Lock()


async def _online(text, voice, path):
    sound, times = b"", []
    async for part in edge_tts.Communicate(text, VOICES[voice], boundary="WordBoundary").stream():
        if part["type"] == "audio":
            sound += part["data"]
        elif part["type"] == "WordBoundary":  # in units of 100 ns
            times.append([part["text"], part["offset"] / 1e7, (part["offset"] + part["duration"]) / 1e7])
    if not sound:
        raise RuntimeError("sin sonido")
    path.with_suffix(".json").write_text(json.dumps(times, ensure_ascii=False), encoding="utf-8")
    path.write_bytes(sound)


def get_kokoro():
    """Download the backup voice one time (about 330 MB), so it is ready when the internet is not."""
    KOKORO.mkdir(parents=True, exist_ok=True)
    for name in _KOKORO_FILES:
        if not (KOKORO / name).exists():
            part = KOKORO / f"{name}.part"
            urllib.request.urlretrieve(_KOKORO_URL + name, part)
            part.replace(KOKORO / name)


@cache
def _kokoro():
    import onnxruntime
    from kokoro_onnx import Kokoro
    if not all((KOKORO / name).exists() for name in _KOKORO_FILES):
        raise RuntimeError("No hay internet y la voz local todavía no está descargada.")
    model, voices = (str(KOKORO / name) for name in _KOKORO_FILES)
    # the graphics card version (DirectML) cannot run this model, so use the processor
    return Kokoro.from_session(onnxruntime.InferenceSession(model, providers=["CPUExecutionProvider"]), voices)


def say(text, voice="Denise"):
    """Path of the sound of this text: .mp3 from the online voice, or .wav from the local one."""
    text = " ".join(text.split())
    name = hashlib.sha1(f"{voice}\0{text}".encode()).hexdigest()[:16]
    path = SOUNDS / f"{name}.mp3"
    with _lock:
        SOUNDS.mkdir(parents=True, exist_ok=True)
        if path.exists():
            return path
        try:
            asyncio.run(asyncio.wait_for(_online(text, voice, path), 12))
            return path
        except Exception as e:
            print("online voice:", type(e).__name__, e)
        path = path.with_suffix(".wav")
        if not path.exists():
            import soundfile
            sound, rate = _kokoro().create(text, voice="ff_siwis", lang="fr-fr")
            soundfile.write(path, sound, rate)
        return path


def word_times(path):
    """[word, start, stop] in seconds for an online sound. Empty for the local voice."""
    file = path.with_suffix(".json")
    return json.loads(file.read_text(encoding="utf-8")) if path.suffix == ".mp3" and file.exists() else []
