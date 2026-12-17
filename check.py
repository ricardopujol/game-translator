"""Quick checks of the logic that needs no screen, sound or internet: uv run python check.py"""
from gametranslator.screen import _same_block, sentence


def words(text):
    return [{"text": t} for t in text.split()]


def sentence_of(text, word):
    block = words(text)
    return sentence(block, [w["text"] for w in block].index(word))


HADES = "Bonjour, Père. Le pillage s'est très bien passé, c'est gentil de t'en inquiéter. J'y retourne donc de ce pas, si tu veux bien m'excuser."
assert sentence_of(HADES, "Père.") == "Bonjour, Père."
assert sentence_of(HADES, "gentil") == "Le pillage s'est très bien passé, c'est gentil de t'en inquiéter."
assert sentence_of(HADES, "pas,") == "J'y retourne donc de ce pas, si tu veux bien m'excuser."
assert sentence_of("« Marché conclu ! » Il part.", "conclu") == "« Marché conclu ! »"
assert sentence_of("M. Durand arrive. Il parle.", "Durand") == "M. Durand arrive."
assert sentence_of("« Aki, se présente-t- elle avec un sourire.", "Aki,") == "« Aki, se présente-t-elle avec un sourire."
assert sentence_of("Une grande aven- ture commence.", "Une") == "Une grande aventure commence."
assert sentence_of("sans point", "sans") == "sans point"

assert _same_block((100, 100, 500, 130), (100, 135, 300, 165))        # next line, same left edge
assert _same_block((100, 100, 500, 130), (200, 135, 400, 165))        # centred text
assert not _same_block((100, 100, 500, 130), (100, 200, 500, 230))    # too far down
assert not _same_block((100, 100, 500, 150), (100, 155, 500, 180))    # title above smaller text

print("ok")
