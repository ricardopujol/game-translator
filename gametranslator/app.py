"""The app: F8 freezes the game, F8 again goes back to it, and the page calls the Api class."""
import base64
import ctypes
import functools
import hashlib
import io
import sys
import threading
import time
import traceback
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # true pixels on each monitor; before any window exists

import webview  # noqa: E402

from . import brain, hold, screen, words  # noqa: E402
from .store import HOME, Store  # noqa: E402

user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
TITLE = "Juegos en francés"
kernel32 = ctypes.windll.kernel32
kernel32.GetModuleHandleW.restype = ctypes.c_void_p
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
KEYS = {f"F{n}": 0x6F + n for n in range(1, 13)} | {"Pausa": 0x13}


class Keys(threading.Thread):
    """One global key: the first press freezes the game, the next press goes back to it.

    A low-level hook takes both the press and the release, so no game ever sees the key.
    (A Windows hot key takes only the press, and some games act on the release.)
    """

    def __init__(self, key, on_press):
        super().__init__(daemon=True)
        self.key, self.on_press, self.ok, self.down = key, on_press, False, False
        self.done = threading.Event()
        self.start()
        self.done.wait(5)

    def run(self):
        self.proc = HOOKPROC(self._hook)  # keep a reference, or Windows calls freed memory
        self.ok = bool(user32.SetWindowsHookExW(13, self.proc, kernel32.GetModuleHandleW(None), 0))  # WH_KEYBOARD_LL
        self.done.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass

    def _hook(self, code, kind, data):
        # shortcut: each key of the computer passes through Python; fine while the app does no long pure-Python work
        if code == 0 and ctypes.cast(data, ctypes.POINTER(wintypes.DWORD))[0] == KEYS.get(self.key):
            if kind in (0x100, 0x104):  # key down, also the repeats while it is held
                if not self.down:
                    self.down = True
                    threading.Thread(target=self.on_press, daemon=True).start()
            else:
                self.down = False
            return 1
        return user32.CallNextHookEx(None, code, kind, data)

    def change(self, key):
        self.key = key
        return True


def answer(method):
    """Each call from the page gets {ok: value} or {error: text}, so the page can always say what happened."""
    @functools.wraps(method)
    def run(*args):
        try:
            return {"ok": method(*args)}
        except brain.BrainError as e:
            return {"error": str(e), "limit": e.limit}
        except Exception as e:
            traceback.print_exc()
            return {"error": str(e) or type(e).__name__, "limit": False}
    return run


class Api:
    def __init__(self, store):
        self._store = store
        self._game = self._img = self._place = self._window = self._back = self._keys = None
        self._blocks, self._frozen, self._busy = [], False, threading.Lock()

    # ---- freeze and return ----
    def _freeze(self):
        if self._frozen or not self._busy.acquire(blocking=False):
            return
        try:
            self._back, exe, title = screen.foreground()
            if exe == "scummvm.exe":  # one program for many games, so the title tells them apart
                exe = f"{exe} {title}"
            self._img, self._place = screen.grab()
            self._game = self._store.game(exe or "desconocido", title)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(self._back, ctypes.byref(pid))
            settings = self._store.settings()
            hold.hold(pid.value, settings["mute"], settings["pause"])  # after the picture, before our window
            self._blocks, self._frozen = [], True
            self._window.evaluate_js("freeze()")
        except Exception:
            self._frozen = False
            hold.release()
            traceback.print_exc()
        finally:
            self._busy.release()

    def _escape(self):
        if not self._frozen:
            return
        self._frozen = False
        self._stop()
        self._window.evaluate_js("leave()")
        self._window.hide()
        hold.release()
        if self._back:
            time.sleep(0.15)  # a game that was paused needs a moment to handle the focus change
            if user32.IsIconic(self._back):  # some full-screen games minimize when they lose the focus
                user32.ShowWindow(self._back, 9)  # restore
            user32.SetForegroundWindow(self._back)

    def _stop(self):
        ear = sys.modules.get("gametranslator.ear")
        if ear:
            ear.stop()

    @answer
    def frame(self):
        out = io.BytesIO()
        self._img.save(out, "JPEG", quality=90)
        game = self._game["id"]
        return {"img": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode(),
                "w": self._img.width, "h": self._img.height, "black": screen.is_black(self._img),
                "title": self._game["title"], "remind": self._game["remind"],
                "new_lines": self._store.new_lines(game), "words": self._store.words(game),
                "story": self._store.story(game), "settings": self._store.settings(), "anki": False}

    @answer
    def show(self):
        if not self._frozen:
            return
        p, hwnd = self._place, self._window.native.Handle.ToInt64()
        self._window.show()
        user32.SetWindowPos(hwnd, -1, p["left"], p["top"], p["width"], p["height"], 0x0040)  # on top, show
        user32.SetForegroundWindow(hwnd)

    @answer
    def read(self):
        self._blocks = screen.read(self._img)
        return self._blocks

    # ---- word ----
    @answer
    def look(self, block, start, stop):
        chosen = self._blocks[block]
        text = words.clean(" ".join(w["text"] for w in chosen[start:stop + 1]))
        first, last = screen.sentence(chosen, start), screen.sentence(chosen, stop)
        sentence = first if first == last else f"{first} {last}"
        return {"phrase": text, "dict": words.lookup(text), "sentence": sentence}

    def _scene(self):
        game = self._game["id"]
        told = "\n".join(t["text"] for t in reversed(self._store.story(game)))
        return self._game["title"], told[-4000:], self._store.recent_lines(game)

    @answer
    def explain(self, sentence, chosen, exact):
        title, told, lines = self._scene()
        key = hashlib.sha1("\0".join(["root", sentence, chosen, str(exact), told]).encode()).hexdigest()
        found = self._store.cached(key)
        if not found:
            found = brain.explain(sentence, chosen, title, told, lines, exact)
            self._store.keep(key, found)
        self._store.add_line(self._game["id"], found.get("sentence", sentence))
        self._window.evaluate_js(f"S.frame.new_lines = {self._store.new_lines(self._game['id'])}")
        # the dictionary line must fit the full expression, not only the word that he selected
        return found | {"dict": words.lookup(found["phrase"])}

    @answer
    def to_french(self, text):
        key = "fr\0" + " ".join(text.lower().split())
        found = self._store.cached(key)
        if not found:
            found = brain.to_french(text.strip()[:200], self._game["title"])
            self._store.keep(key, found)
        return found

    @answer
    def ask(self, question, phrase, sentence):
        return brain.ask(question, phrase, sentence, *self._scene())

    @answer
    def save(self, word):
        self._store.save_word(self._game["id"], word)
        self._send()
        return self._store.words(self._game["id"])

    @answer
    def words(self):
        return self._store.words(self._game["id"])

    @answer
    def remove_word(self, item):
        self._store.remove_word(item)
        return self._store.words(self._game["id"])

    # ---- sound ----
    @answer
    def voice(self, text):
        from . import voice
        path = voice.say(text, self._store.settings()["voice"])
        kind = "mpeg" if path.suffix == ".mp3" else "wav"
        return f"data:audio/{kind};base64," + base64.b64encode(path.read_bytes()).decode()

    @answer
    def record(self, kind):
        from . import ear
        ear.record(until_silence=kind == "say", device=self._store.settings()["device"])

    @answer
    def mics(self):
        from . import ear
        return ear.mics()

    @answer
    def stop(self):
        self._stop()

    @answer
    def score(self, phrase):
        from . import ear
        result = ear.score(phrase)
        self._store.set_score(self._game["id"], phrase, result["score"])
        return result

    @answer
    def dictate(self):
        from . import ear
        return ear.dictate()

    # ---- story ----
    @answer
    def correct(self, text):
        return brain.correct(text)

    @answer
    def keep_story(self, text, original):
        game = self._game["id"]
        self._store.add_story(game, text, original)
        return {"story": self._store.story(game), "new_lines": self._store.new_lines(game)}

    @answer
    def forget(self, item):
        self._store.remove_story(item)
        return self._store.story(self._game["id"])

    # ---- Anki, settings, start window ----
    def _send(self):
        from . import anki
        threading.Thread(target=anki.send, args=(self._store,), daemon=True).start()

    @answer
    def anki(self):
        from . import anki
        return anki.is_open()

    @answer
    def set(self, key, value):
        if key == "key" and not self._keys.change(value):
            raise RuntimeError(f"Otro programa usa {value}.")
        self._store.set(key, value)
        return self._store.settings()

    @answer
    def set_remind(self, count):
        self._store.set_remind(self._game["id"], count)
        return count

    def start_state(self):
        game = self._store.last_game()
        return {"key": self._keys.key, "key_ok": self._keys.ok, "game": game and game["title"],
                "words": len(self._store.words(game["id"])) if game else 0}


def main():
    store = Store()
    hold.release_old()
    if Path(sys.executable).stem.lower() == "pythonw":  # started without a console: keep the messages in a file
        sys.stdout = sys.stderr = open(HOME / "app.log", "w", encoding="utf-8", buffering=1)
    api = Api(store)
    api._keys = Keys(store.settings()["key"], lambda: api._escape() if api._frozen else api._freeze())
    ui = Path(__file__).parent / "ui"
    start = webview.create_window(TITLE, str(ui / "start.html"), js_api=api, width=460, height=280, resizable=False)
    api._window = webview.create_window(f"{TITLE} (imagen)", str(ui / "index.html"), js_api=api, hidden=True,
                                        frameless=True, easy_drag=False, on_top=True, background_color="#06201f")
    start.events.closed += api._window.destroy
    start.events.closed += hold.release

    def warm():  # load the slow parts now, so the first F8 is fast
        screen.warm_up()
        words.lookup("bonjour")
        from . import ear, voice
        ear.warm_up()
        api._send()
        voice.get_kokoro()
    webview.start(lambda: threading.Thread(target=warm, daemon=True).start())


if __name__ == "__main__":
    main()
