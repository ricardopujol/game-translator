"""Offline French to Spanish dictionary (FreeDict / WikDict, CC BY-SA 4.0). It answers when Claude cannot."""
import gzip
import io
import json
import re
import tarfile
import urllib.request
from functools import cache

import simplemma

from .store import HOME

URL = ("https://download.freedict.org/dictionaries/fra-spa/2026.12.07/"
       "freedict-fra-spa-2026.12.07.dictd.tar.xz")
FILE = HOME / "fra-spa.json"
_DIGITS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

# Small words: the dictionary is long or odd for these, and they are in every line.
SMALL = {
    "le": "el", "la": "la", "les": "los; las", "l'": "el; la", "un": "un", "une": "una", "des": "unos; de los",
    "du": "del", "de": "de", "d'": "de", "à": "a; en", "au": "al", "aux": "a los", "et": "y", "ou": "o", "où": "donde",
    "je": "yo", "j'": "yo", "tu": "tú", "il": "él", "elle": "ella", "on": "uno; nosotros", "nous": "nosotros",
    "vous": "usted; ustedes", "ils": "ellos", "elles": "ellas", "me": "me", "m'": "me", "te": "te", "t'": "te",
    "se": "se", "s'": "se; si", "lui": "le; a él; a ella", "leur": "les; su", "y": "allí; a eso", "en": "en; de eso",
    "ne": "no", "n'": "no", "pas": "no; paso", "que": "que", "qu'": "que", "qui": "quien; que", "ce": "este; eso",
    "c'": "eso", "cet": "este", "cette": "esta", "ces": "estos", "moi": "mí; yo", "toi": "ti; tú", "est": "es; está",
    "suis": "soy; estoy", "es": "eres; estás", "sont": "son; están", "a": "ha; tiene", "ai": "he; tengo",
    "as": "has; tienes", "ont": "han; tienen", "si": "si; sí", "mais": "pero", "dans": "en", "pour": "para; por",
    "par": "por", "sur": "sobre", "avec": "con", "sans": "sin", "plus": "más; ya no", "mon": "mi", "ma": "mi",
    "ton": "tu", "ta": "tu", "son": "su", "sa": "su",
}


def _number(text):
    value = 0
    for c in text:
        value = value * 64 + _DIGITS.index(c)
    return value


def _meanings(entry):
    """Spanish words of one dictd entry. Lines with a capital or a bracket are French definitions."""
    out = []
    for line in entry.splitlines()[1:]:
        line = re.sub(r"\s*\d+\.\s*$", "", re.sub(r"^\s*\d+\.\s*", "", line)).strip()
        if line and len(line) < 90 and (line[0].islower() or line[0] in "¡¿") and "→" not in line:
            out += [w.strip() for w in line.split(",")]
    return list(dict.fromkeys(w for w in out if w))


def _build():
    """Download the dictionary one time (about 2 MB) and keep the Spanish words and the sounds."""
    with urllib.request.urlopen(URL, timeout=60) as answer:
        tar = tarfile.open(fileobj=io.BytesIO(answer.read()))
    files = {m.name.rsplit(".", 1)[-1]: tar.extractfile(m).read() for m in tar.getmembers()
             if m.name.endswith((".index", ".dz"))}
    data, book = gzip.decompress(files["dz"]), {}
    for row in files["index"].decode("utf-8").splitlines():
        word, start, size = row.split("\t")[:3]
        if word.startswith("00"):
            continue
        entry = data[_number(start):_number(start) + _number(size)].decode("utf-8")
        ipa = re.search(r"/([^/]+)/", entry.splitlines()[0])
        old = book.setdefault(word.lower(), {"es": [], "ipa": ipa.group(1).replace(".", "") if ipa else ""})
        old["es"] = list(dict.fromkeys(old["es"] + _meanings(entry)))[:6]
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(book, ensure_ascii=False), encoding="utf-8")


@cache
def _book():
    if not FILE.exists():
        _build()
    return json.loads(FILE.read_text(encoding="utf-8"))


def clean(text):
    """The words without the marks around them, with one kind of apostrophe."""
    return re.sub(r"^[\s«»“”\"(),.;:!?…—–-]+|[\s«»“”\"(),.;:!?…—–-]+$", "", text.replace("’", "'"))


def _one(word, count):
    word = word.lower()
    if word in SMALL:
        return SMALL[word].split("; ")[:count]
    book = _book()
    for form in (word, simplemma.lemmatize(word, lang="fr").lower()):
        if book.get(form, {}).get("es"):
            return book[form]["es"][:count]
    return []


def lookup(text):
    """Spanish for a word or a phrase: the full phrase if the dictionary has it, or each word joined with +."""
    phrase = clean(text).lower()
    whole = _book().get(phrase, {})
    if " " in phrase and whole.get("es"):
        return "; ".join(whole["es"][:3])
    parts = [p for p in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*'?", phrase)]
    if len(parts) == 1:
        return "; ".join(_one(parts[0], 3))
    return " + ".join("/".join(found) for p in parts if (found := _one(p, 2)))


def ipa(text):
    """Dictionary sound of a single word in its base form, or an empty string."""
    return _book().get(clean(text).lower(), {}).get("ipa", "")
