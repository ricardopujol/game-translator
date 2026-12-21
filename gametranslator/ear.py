"""The microphone: record, score the pronunciation, and write down a spoken story. All of it stays on the computer."""
import re
import threading
import time
from functools import cache, lru_cache

import numpy as np

from . import voice, words

RATE = 16000
LATE = 0.05  # the model marks sounds a little after the word starts; 4 of 262 sounds go wrong with this value
_stop = threading.Event()
_last = None  # the last recording, at 16 kHz


# ---- record ----
def stop():
    _stop.set()


def mics():
    """Names of the microphones. DirectSound gives full names and accepts any sample rate."""
    # shortcut: the list is made one time, so a microphone that is connected later needs a new start of the app
    import sounddevice
    api = next(a for a in sounddevice.query_hostapis() if "DirectSound" in a["name"])
    found = [sounddevice.query_devices(i) for i in api["devices"] if i != api["default_input_device"]]
    return {"default": sounddevice.query_devices(kind="input")["name"],
            "names": [d["name"] for d in found if d["max_input_channels"]]}


def _device(name):
    """The chosen microphone, or the Windows one if none is chosen or it is not connected."""
    import sounddevice
    api = next(a for a in sounddevice.query_hostapis() if "DirectSound" in a["name"])
    found = (d for d in map(sounddevice.query_devices, api["devices"]) if d["max_input_channels"] and d["name"] == name)
    return next(found, None) or sounddevice.query_devices(kind="input")


def record(until_silence=True, device=""):
    """Record until he stops talking (a phrase) or until stop() (a story)."""
    global _last
    import sounddevice
    from scipy.signal import resample_poly
    _stop.clear()
    _last = None
    chunks = []
    try:
        mic = _device(device)
        rate = int(mic["default_samplerate"])
        # two channels, because an audio interface can have the microphone on its second input
        stream = sounddevice.InputStream(device=mic["index"], samplerate=rate, channels=min(2, mic["max_input_channels"]),
                                         dtype="float32", blocksize=rate // 20,
                                         callback=lambda data, *_: chunks.append(data.sum(1)))
        stream.start()
    except (sounddevice.PortAudioError, ValueError) as e:
        raise RuntimeError("No puedo usar el micrófono. Revisa que esté conectado y permitido en Windows.") from e
    with stream:
        start, seen, spoke, quiet, floor = time.monotonic(), 0, False, 0, None
        while not _stop.is_set() and time.monotonic() - start < (20 if until_silence else 180):
            time.sleep(0.05)
            for chunk in chunks[seen:]:
                seen += 1
                level = float(np.sqrt(np.mean(chunk ** 2)))
                floor = level if floor is None else min(level, floor * 1.02)
                if level > max(0.008, floor * 4):
                    spoke, quiet = True, 0
                else:
                    quiet += 1
            # 2.5 s of quiet, because he speaks slowly; "Parar" stops it sooner
            if until_silence and (spoke and quiet > 50 or not spoke and time.monotonic() - start > 7):
                break
    sound = np.concatenate(chunks) if chunks else np.zeros(1, np.float32)
    if not spoke:
        raise RuntimeError(f"No te escuché con «{mic['name']}». Habla más cerca, o elige otro micrófono en Ajustes.")
    _last = resample_poly(sound, RATE, rate).astype(np.float32)


# ---- hear the sounds ----
@cache
def _model():
    import torch
    from transformers import AutoModelForCTC, Wav2Vec2Processor
    name = "Cnam-LMSSC/wav2vec2-french-phonemizer"
    torch.set_num_threads(4)  # leave the processor for the game
    return Wav2Vec2Processor.from_pretrained(name), AutoModelForCTC.from_pretrained(name).eval()


def sounds(audio):
    """French sounds in the audio: [sound, second, word number that the model hears]. A nasal vowel is one sound."""
    import torch
    processor, model = _model()
    with torch.no_grad():
        best = model(**processor(audio, sampling_rate=RATE, return_tensors="pt")).logits[0].argmax(-1).tolist()
    blank, out, before, number = processor.tokenizer.pad_token_id, [], None, 0
    for i, token in enumerate(best):
        if token != before and token != blank:
            text = processor.tokenizer.convert_ids_to_tokens(token)
            if text == "\u0303" and out:
                out[-1][0] += text
            elif text in ("|", " "):
                number = out[-1][2] + 1 if out else 0
            elif text not in ("ː", "ˈ", "ˌ", "<s>", "</s>", "<unk>"):
                out.append([text, i * len(audio) / len(best) / RATE, number])
        before = token
    return out


@lru_cache(200)
def _example(phrase, who):
    """The sounds of a French voice, each one with the number of its word."""
    import soundfile
    from scipy.signal import resample_poly
    path = voice.say(phrase, who)
    audio, rate = soundfile.read(path, dtype="float32")
    audio = audio if audio.ndim == 1 else audio.mean(1)
    heard = sounds(resample_poly(audio, RATE, rate).astype(np.float32))
    parts = phrase.split()
    times = voice.word_times(path)
    if heard and heard[-1][2] == len(parts) - 1:  # the model heard the same number of words
        return [(s, number) for s, _, number in heard]
    if len(times) == len(parts):
        starts = [t[1] + LATE for t in times]
        return [(s, max((i for i, t in enumerate(starts) if t <= at), default=0)) for s, at, _ in heard]
    # shortcut: no word times, so the sounds are shared by the number of letters; only for the local voice
    ends = np.cumsum([len(p) for p in parts]) / sum(len(p) for p in parts)
    return [(s, int(np.searchsorted(ends, (i + 0.5) / len(heard)))) for i, (s, _, _) in enumerate(heard)]


# ---- compare ----
# French people also mix these, so they count as a small mistake
_NEAR = [{"e", "ɛ"}, {"o", "ɔ"}, {"ø", "œ", "ə"}, {"a", "ɑ"}, {"ɛ̃", "œ̃"}, {"y", "ɥ"}, {"u", "w"}, {"i", "j"}]


def _cost(a, b):
    return 0 if a == b else 0.25 if any(a in near and b in near for near in _NEAR) else 1


def align(good, heard):
    """Cheapest way to turn `good` into `heard`: (cost, [(good index or None, heard index or None, cost)])."""
    n, m = len(good), len(heard)
    table = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i and j:
                table[i][j] = min(table[i - 1][j - 1] + _cost(good[i - 1], heard[j - 1]),
                                  table[i - 1][j] + 1, table[i][j - 1] + 1)
            else:
                table[i][j] = float(i + j)
    steps, i, j = [], n, m
    while i or j:
        if i and j and table[i][j] == table[i - 1][j - 1] + _cost(good[i - 1], heard[j - 1]):
            i, j = i - 1, j - 1
            steps.append((i, j, _cost(good[i], heard[j])))
        elif i and table[i][j] == table[i - 1][j] + 1:
            i -= 1
            steps.append((i, None, 1))
        else:
            j -= 1
            steps.append((None, j, 1))
    return table[n][m], steps[::-1]


_TIPS = {
    "ʃ": "la «ch» francesa suena como «sh», sin el golpe de la «ch» de «chico».",
    "ʒ": "la «j» y la «ge» suenan como una «sh» con voz, como la «ll» de Buenos Aires.",
    "y": "para la «u» francesa, di «i» con los labios en forma de «u».",
    "ɥ": "empieza con una «i» con los labios en forma de «u», muy corta.",
    "ø": "para «eu», di «e» con los labios redondos.",
    "œ": "para «eu», di una «e» abierta con los labios redondos.",
    "ə": "la «e» sin acento es corta y débil, con los labios redondos.",
    "e": "la «é» es una «e» cerrada, con los labios estirados.",
    "ɛ": "la «è» es una «e» más abierta que la española.",
    "ʁ": "la «r» francesa sale de la garganta, como una «j» suave con voz.",
    "z": "esta «s» suena con voz, como el zumbido de una abeja.",
    "v": "para la «v», pon los dientes sobre el labio de abajo. No es una «b».",
    "ɑ̃": "para «an» o «en», di «a» por la nariz y no pronuncies la «n».",
    "ɔ̃": "para «on», di «o» por la nariz y no pronuncies la «n».",
    "ɛ̃": "para «in» o «ain», di una «e» abierta por la nariz y no pronuncies la «n».",
    "œ̃": "para «un», di una «e» abierta por la nariz y no pronuncies la «n».",
    "u": "«ou» suena como la «u» española.",
    "o": "esta «o» es cerrada, con los labios muy redondos.",
    "ɔ": "esta «o» es más abierta que la española.",
    "b": "cierra los labios del todo para la «b».",
    "d": "para la «d», la lengua golpea detrás de los dientes. No es suave como en «nada».",
    "ɡ": "la «g» es fuerte, como en «gato», también entre vocales.",
    "s": "el sonido «s» va sin voz y no se aspira.",
}


def _tip(steps, good, places, heard, parts):
    """One tip: the first real mistake in the weakest word, with a rule if there is one."""
    def mistakes(number):
        return [(g, h) for g, h, cost in steps if cost == 1 and g is not None and places[g] == number]
    order = sorted(range(len(parts)), key=lambda n: -len(mistakes(n)))
    for number in order:
        found = sorted(mistakes(number), key=lambda x: good[x[0]] not in _TIPS)
        if found:
            g, h = found[0]
            rule = _TIPS.get(good[g], "un sonido no se oyó bien. Escucha la frase y repítela más lento.")
            return f"En «{words.clean(parts[number])}», {rule}"
    if any(g is None for g, _, _ in steps):
        return "Agregaste un sonido. Muchas letras finales no se pronuncian en francés."
    return "Todos los sonidos son correctos."


def compare(heard, example, phrase):
    """Score of the heard sounds against one example [(sound, word number)]."""
    parts, good, places = phrase.split(), [s for s, _ in example], [n for _, n in example]
    cost, steps = align(good, heard)
    lost, size, place = [0.0] * len(parts), [0] * len(parts), places[0] if places else 0
    for n in places:
        size[n] += 1
    for g, _, price in steps:
        place = place if g is None else places[g]  # an extra sound belongs to the word before it
        lost[place] += price
    return {"score": round(100 * max(0, 1 - cost / max(len(good), len(heard), 1))),
            "words": [{"text": p, "score": round(100 * max(0, 1 - lost[i] / size[i])) if size[i] else 100}
                      for i, p in enumerate(parts)],
            "tip": _tip(steps, good, places, heard, parts)}


def score(phrase, audio=None):
    """Compare the recording with both French voices, and with the dictionary for one word. The best match counts."""
    audio = _last if audio is None else audio
    if audio is None:
        raise RuntimeError("No hay grabación. Prueba otra vez.")
    phrase = words.clean(phrase)
    phrase = re.sub(r"\s+([!?:;»…]+)", "", phrase)  # marks that stand alone are not words
    heard = [s for s, _, _ in sounds(audio)]
    if not heard:
        raise RuntimeError("No te escuché bien. Prueba otra vez.")
    examples = [_example(phrase, who) for who in voice.VOICES]
    book = words.ipa(phrase) if " " not in phrase else ""
    if book:
        examples.append([(s, 0) for s in re.findall(r"[^\W\d_]\u0303?", book)])
    best = max((compare(heard, e, phrase) for e in examples if e), key=lambda r: r["score"])
    if best["score"] < 35:  # too far away for a tip about one sound
        best["tip"] = "Se oyó algo muy distinto. Escucha la frase y dila más lento."
    return best


# ---- spoken story ----
@cache
def _writer():
    from faster_whisper import WhisperModel
    # shortcut: on the processor, about 1.5 s for each second of speech; use the graphics card if that is too slow
    return WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=6)


def dictate(audio=None):
    audio = _last if audio is None else audio
    if audio is None:
        raise RuntimeError("No hay grabación. Prueba otra vez.")
    parts, _ = _writer().transcribe(audio, language="fr", beam_size=1, vad_filter=True,
                                    condition_on_previous_text=False)
    text = " ".join(p.text.strip() for p in parts)
    if not text:
        raise RuntimeError("No entendí lo que dijiste. Prueba otra vez.")
    return text


def warm_up():
    sounds(np.zeros(RATE, np.float32))
