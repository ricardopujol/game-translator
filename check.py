"""Quick checks of the logic that needs no screen, sound or internet: uv run python check.py"""
from gametranslator.brain import compare
from gametranslator.screen import _same_block, sentence
from gametranslator.store import Store
from gametranslator.words import lookup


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

# corrections: the pieces always join into the original and into the corrected text
fixed = compare("J’ai allé à le pont. Le marchand a vendu moi une épée.", "Je suis allé au pont. Le marchand m'a vendu une épée.")
assert fixed["pieces"][:4] == [{"wrong": "J'ai", "right": "Je suis"}, "allé", {"wrong": "à le", "right": "au"}, "pont. Le marchand"]
assert fixed["pieces"][4] == {"wrong": "a vendu moi", "right": "m'a vendu"}
for side, full in (("wrong", "original"), ("right", "corrected")):
    joined = " ".join(p if isinstance(p, str) else p[side] for p in fixed["pieces"])
    assert " ".join(joined.split()) == fixed[full]
assert compare("C'est bon.", "C'est bon.")["count"] == 0

# storage: the reminder counts new lines since the last story text, also after that text is removed
store = Store(":memory:")
game = store.game("hades.exe", "Hades")["id"]
assert store.game("hades.exe", "Hades")["remind"] == 5
for line in ("un", "deux", "deux"):
    store.add_line(game, line)
assert store.new_lines(game) == 2 and store.recent_lines(game) == ["un", "deux"]
store.add_story(game, "Je suis là.", "Je suis là.")
store.add_line(game, "trois")
assert store.new_lines(game) == 1
store.remove_story(store.story(game)[0]["id"])
assert store.new_lines(game) == 1
store.save_word(game, {"phrase": "ce pas", "es": "ahora mismo", "score": 60})
store.save_word(game, {"phrase": "gentil", "es": "amable"})
store.set_score(game, "ce pas", 50)
assert [(w["phrase"], w["score"]) for w in store.words(game)] == [("gentil", None), ("ce pas", 60)]

# dictionary (downloads about 2 MB the first time)
for text in ("marché", "l'épée", "attend", "Elle t’attend", "pillage,", "vaisseau", "en vouloir à"):
    print(f"{text}: {lookup(text)}")
assert "mercado" in lookup("Marché") and "esperar" in lookup("attend") and "espada" in lookup("l'épée")

print("ok")
