"""Read French game pictures with RapidOCR (Latin model, CPU) and print the text, the score and the time.

uv run --no-project --python 3.12 --with rapidocr --with onnxruntime python probes/french_ocr_probe.py <picture>...
"""
import sys
import time
from pathlib import Path

from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

engine = RapidOCR(params={"Rec.lang_type": LangRec.LATIN, "Rec.ocr_version": OCRVersion.PPOCRV5,
                          "Rec.model_type": ModelType.MOBILE, "Global.log_level": "warning"})
for path in sys.argv[1:]:
    engine(path)  # warm-up, not timed
    start = time.perf_counter()
    result = engine(path, return_word_box=True)
    took = time.perf_counter() - start
    print(f"\n== {Path(path).name}: {took:.2f} s, {len(result.txts or [])} lines")
    for text, score, words in zip(result.txts or [], result.scores or [], result.word_results or []):
        print(f"{score:.2f} {text}")
    if result.word_results:
        print("first word boxes:", [(w[0], [list(map(int, p)) for p in w[2]]) for w in result.word_results[0][:3]])
