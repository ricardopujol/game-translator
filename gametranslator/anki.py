"""Sentence cards for Anki, through the AnkiConnect add-on. Words wait in the app until Anki is open."""
import base64
import html
import json
import re
import threading
import urllib.request

URL = "http://127.0.0.1:8765"
DECK = MODEL = "Juegos en francés"
FIELDS = ["Frase", "Expresión", "Significado", "Traducción", "Motivo", "Sonido"]
_FRONT = '<div class="fr">{{Frase}}</div>{{Sonido}}'
_BACK = ('{{FrontSide}}<hr id="answer"><div class="es"><b>{{Significado}}</b></div><div>{{Traducción}}</div>'
         '<div class="why">{{Motivo}}</div>')
_CSS = (".card{font:20px/1.5 sans-serif;text-align:center;color:#14211f;background:#fbfdfc}"
        ".fr{font:700 26px/1.4 Georgia,serif}u{text-decoration-color:#c8402b;text-decoration-thickness:3px}"
        ".why{font-size:16px;color:#4d5f5b}")
_one_at_a_time = threading.Lock()


def _call(action, seconds=15, **params):
    body = json.dumps({"action": action, "version": 6, "params": params}).encode()
    with urllib.request.urlopen(urllib.request.Request(URL, body), timeout=seconds) as reply:
        result = json.load(reply)
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result["result"]


def is_open():
    try:
        return bool(_call("version", seconds=1))
    except OSError:
        return False


def underline(sentence, phrase):
    """The game line as safe HTML, with the phrase underlined."""
    found = re.search(re.escape(phrase), sentence, re.I) if phrase else None
    if not found:
        return html.escape(sentence or phrase)
    a, b = found.span()
    return f"{html.escape(sentence[:a])}<u>{html.escape(sentence[a:b])}</u>{html.escape(sentence[b:])}"


def _card(word):
    from . import voice
    sound = voice.say(word["sentence"] or word["phrase"], "Denise")
    return {
        "deckName": DECK, "modelName": MODEL, "tags": ["juegos", re.sub(r"\s+", "_", word["title"] or "juego")],
        "fields": {"Frase": underline(word["sentence"], word["phrase"]), "Expresión": html.escape(word["phrase"]),
                   "Significado": html.escape(word["es"] or word["dict"] or ""),
                   "Traducción": html.escape(word["sentence_es"] or ""), "Motivo": html.escape(word["why"] or "")},
        "audio": [{"data": base64.b64encode(sound.read_bytes()).decode(), "filename": f"juegos-{sound.name}",
                   "fields": ["Sonido"]}],
        "options": {"allowDuplicate": True},
    }


def send(store):
    """Send each waiting word. If Anki is closed, they wait for the next time."""
    if not _one_at_a_time.acquire(blocking=False):
        return 0
    try:
        waiting = store.unsent_words()
        if not waiting or not is_open():
            return 0
        _call("createDeck", deck=DECK)
        if MODEL not in _call("modelNames"):
            _call("createModel", modelName=MODEL, inOrderFields=FIELDS, css=_CSS,
                  cardTemplates=[{"Name": "Frase", "Front": _FRONT, "Back": _BACK}])
        for word in waiting:
            _call("addNote", note=_card(word))
            store.mark_sent(word["id"])
        return len(waiting)
    finally:
        _one_at_a_time.release()
