"""Make the sample sounds for design/round-3-panel with the Denise voice.

uv run --no-project --python 3.12 --with edge-tts python probes/make_round3_sounds.py design/round-3-panel
"""
import asyncio
import sys
from pathlib import Path

import edge_tts

SOUNDS = {
    "phrase": "Dix pièces d'or et l'épée est à toi. Marché conclu ?",
    "piece": "Dix pièces d'or",
    "epee": "l'épée",
    "toi": "est à toi",
    "vouloir": "en vouloir à",
    "peage": "le péage",
    "etranger": "étranger",
    "tete": "baisser la tête",
}


async def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, text in SOUNDS.items():
        await edge_tts.Communicate(text, "fr-FR-DeniseNeural").save(str(out / f"{name}.mp3"))
        print(name, (out / f"{name}.mp3").stat().st_size)


asyncio.run(main(Path(sys.argv[1])))
