"""Take a picture of the game, read its French text, and find the sentence around a word."""
import ctypes
import re
import sys
from ctypes import wintypes
from functools import cache
from pathlib import Path

import mss
import numpy as np
from PIL import Image

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def grab():
    """Picture of the monitor that has the mouse, and that monitor's place (left, top, width, height)."""
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    with mss.MSS() as shooter:
        screens = shooter.monitors[1:]
        place = next((m for m in screens if m["left"] <= point.x < m["left"] + m["width"]
                      and m["top"] <= point.y < m["top"] + m["height"]), screens[0])
        shot = shooter.grab(place)
    return Image.frombytes("RGB", shot.size, shot.rgb), place


def is_black(img):
    """A game in exclusive full screen gives an empty picture."""
    return max(high for _, high in img.resize((64, 36)).getextrema()) < 8


def foreground():
    """The window in front: its handle, program file and title."""
    hwnd = user32.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(hwnd, title, 300)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if handle:
        kernel32.QueryFullProcessImageNameW(handle, 0, exe, ctypes.byref(size))
        kernel32.CloseHandle(handle)
    return hwnd, Path(exe.value).name.lower(), title.value.strip()


@cache
def _reader():
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
    return RapidOCR(params={"Rec.lang_type": LangRec.LATIN, "Rec.ocr_version": OCRVersion.PPOCRV5,
                            "Rec.model_type": ModelType.MOBILE, "Global.use_cls": False, "Global.log_level": "error",
                            # graphics card: 0.2 to 1.1 s, against 1.2 to 2.8 s on the processor (2026-12-17)
                            "EngineConfig.onnxruntime.use_dml": True})


def warm_up():
    _reader()(np.zeros((64, 64, 3), np.uint8))


def _box(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _same_block(up, low):
    """Is `low` the next line of the text that contains `up`? Same size, close, and lined up."""
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = up, low
    ah, bh = ay1 - ay0, by1 - by0
    h = min(ah, bh)
    lined_up = abs(ax0 - bx0) < 1.2 * h or abs((ax0 + ax1) - (bx0 + bx1)) / 2 < 1.2 * h
    return max(ah, bh) < 1.45 * h and -0.5 * h < by0 - ay1 < 0.9 * h and lined_up


def _words(text, box, parts):
    """Words of one line with their boxes. The reader can split at apostrophes, so spaces decide."""
    x0, y0, x1, y1 = box
    words = text.split()
    letters = sum(map(len, words)) + len(words) - 1
    boxes = [_box(p[2]) for p in parts or []]
    out, at = [], 0
    for i, word in enumerate(words):
        if len(boxes) == len(words):
            bx0, _, bx1, _ = boxes[i]
        else:  # shortcut: equal letter widths, upgrade if the boxes look wrong in a real game
            bx0, bx1 = (x0 + (x1 - x0) * n / letters for n in (at, at + len(word)))
        out.append({"text": word, "x": float(bx0), "y": float(y0), "w": float(bx1 - bx0), "h": float(y1 - y0)})
        at += len(word) + 1
    return out


def read(img):
    """Blocks of text, from top to bottom. A block is a list of words with their boxes in pixels."""
    result = _reader()(np.asarray(img)[:, :, ::-1], return_word_box=True)
    if not result.txts:
        return []
    parts = result.word_results or [None] * len(result.txts)
    lines = sorted(((_box(b), t.strip(), p) for b, t, s, p in zip(result.boxes, result.txts, result.scores, parts)
                    if s > 0.6 and re.search(r"[^\W\d_]{2}|^[àaôyÀAÔY]$", t)), key=lambda line: line[0][1])
    blocks = []
    for box, text, words in lines:
        block = next((b for b in reversed(blocks) if _same_block(b["last"], box)), None)
        if not block:
            block = {"words": []}
            blocks.append(block)
        block["last"] = box
        block["words"] += _words(text, box, words)
    return [b["words"] for b in blocks]


_END = re.compile(r"[.!?…]+[\"»”’)]*$")
_ABBREVIATION = re.compile(r"^(M|MM|Mme|Mlle|Dr|St|Ste|etc|[A-Z])\.$")


def sentence(words, index):
    """The sentence around word `index`. A block is a list of words (dicts with "text")."""
    texts = [w["text"] for w in words]

    def ends(i):
        mark = texts[i - 1] + texts[i] if i and re.fullmatch(r"[»”]+", texts[i]) else texts[i]
        if not _END.search(mark) or _ABBREVIATION.match(texts[i]):
            return False
        # French puts a space before » and before ! and ?, so a lone mark still belongs to this sentence
        return i + 1 >= len(texts) or not re.fullmatch(r"[»”!?…]+", texts[i + 1])

    start = index
    while start and not ends(start - 1):
        start -= 1
    stop = index
    while stop < len(texts) - 1 and not ends(stop):
        stop += 1
    text = " ".join(texts[start:stop + 1])
    # a word cut at the end of a line: "présente-t- elle", "aven- ture"
    return re.sub(r"(\w-[tT]-) (?=\w)", r"\1", re.sub(r"(\w{2,})- (?=[a-zà-ÿ])", r"\1", text))


if __name__ == "__main__":
    import time
    picture = Image.open(sys.argv[1]).convert("RGB")
    read(picture)
    start = time.perf_counter()
    found = read(picture)
    print(f"{time.perf_counter() - start:.1f} s")
    for n, b in enumerate(found):
        print(n, [w["text"] for w in b])
        print("   ->", list(dict.fromkeys(sentence(b, i) for i in range(len(b)))))
