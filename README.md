# game-translator

A Windows app for learning French with video games. Press one key and the game freezes, then click any word on screen and it explains what it means in Spanish, in that sentence. It also says the phrase in French, scores how you say it, and corrects the story you tell about the game in French.

## Why I built it

I'm learning French, and I'd rather play games in French than do drills. The problem was looking things up. Every time a line lost me I had to alt-tab, type it into a translator and come back, and by then the dialogue had moved on. Translators also miss idioms. "Il m'en veut" has nothing to do with wanting.

So I wanted one key. I press F8, the game stops and goes quiet, I click the word, and Claude tells me what it means right there, using what's happened in the story so far. Then I can hear it, say it, and send it to Anki. F8 again and I'm back in the game.

It reads a picture of the screen, so it works with any game and never touches the game's memory. I've been using it with an old point-and-click adventure running in ScummVM.

## What you need

- Windows 10 or 11.
- [uv](https://docs.astral.sh/uv/). It installs Python 3.12 for you if you don't have it.
- [Claude Code](https://docs.claude.com/en/docs/claude-code), installed and logged in. The app runs `claude -p` with your own login, so lookups count against your Claude plan. There's no API key to set. If your Claude Code is set up with an API key instead of a plan, each lookup costs API money.
- About 6 GB of free disk for the packages and the models.
- Optional: a microphone, for the pronunciation score and for dictating your story.
- Optional: [Anki](https://apps.ankiweb.net/) with the AnkiConnect add-on (code `2055492159`). Saved words go to the deck "Juegos en francés".

The interface and the explanations are in Spanish, so it's for Spanish speakers playing in French.

## Quick start

```
git clone https://github.com/ricardopujol/game-translator.git
cd game-translator
uv sync
uv run python check.py
```

`uv sync` takes a few minutes the first time. `check.py` downloads a 2 MB dictionary, prints a few lookups and ends with `ok`.

Then double-click `Juegos en francés.cmd`. A small window opens. On the first start the speech and voice models download in the background (about 2 GB), so give it a few minutes before your first F8.

Put the game in borderless window mode and press F8.

| Key or action | What happens |
|---|---|
| F8 | Freezes the picture, mutes the game and pauses it. Press it again to go back. You can change the key in Ajustes. |
| Click a word | Explains the word, or the whole expression it's part of |
| Drag over words | Explains exactly that phrase |

## How it works

F8 grabs the screen with `mss`, and RapidOCR reads the French on the graphics card (ONNX Runtime with DirectML). While the picture's up, the app suspends the game's process and mutes only that game's sound. F8 again gives both back.

When you click a word, the sentence, the word and the last lines you looked at go to Claude Sonnet through `claude -p`. A local FreeDict dictionary shows a plain meaning next to it, and it still answers when Claude can't.

The French voice is one of two Microsoft online voices through `edge-tts`, Denise or Henri, which you pick in Ajustes. If the online voice fails, the app falls back to Kokoro on its own, running locally. To score you, a French phoneme model (`Cnam-LMSSC/wav2vec2-french-phonemizer`) compares the sounds you made with the ones you should have made, and tells you in Spanish what to fix.

In the story journal you tell what happened in French, typed or spoken (faster-whisper on the processor), and Claude corrects it with a short reason for each fix.

Everything it saves is in `%LOCALAPPDATA%\game-translator`: `app.db`, the sounds, the dictionary and `app.log`.

The `design/` folder has the five mock-ups I made before building it, and `probes/` has the small tests behind them.

## Privacy

The microphone sound stays on your computer. The text you look up and your story go to Claude. Each phrase you play goes to Microsoft's voice service. When you score your pronunciation, the phrase also goes to Microsoft once for each of the two voices, so the app can compare you with both. The app keeps every sound it gets, so a phrase goes out only the first time.

## Limits

- Windows only. The key, the pause and the mute all use Windows calls.
- French to Spanish only, and the interface is in Spanish.
- A game in exclusive full screen can give a black picture. Use borderless window mode.
- Pixel fonts trip up the text reader. Claude fixes most misread letters, not all of them.
- The pause suspends the whole game process. That's fine for single-player games. Turn it off in Ajustes for online games or anything with anti-cheat.
- Dictation is slow: 13 to 16 seconds for about 7 seconds of speech.
- I tuned the pronunciation score with computer voices, and I'm still testing it with my own voice. Take the number as a hint.
- It's a prototype I built for myself. `check.py` covers the logic that needs no screen or sound, and that's all the testing there is.

## Check

```
uv run python check.py
```

## License

MIT, © Ricardo Pujol. See [LICENSE](LICENSE).

Dictionary: FreeDict / WikDict fra-spa (from Wiktionary), CC BY-SA 4.0, downloaded on first use. Fonts: Alegreya and Alegreya Sans, SIL Open Font License (the licences are in `gametranslator/ui/fonts`). Voices: edge-tts and Kokoro. Models: RapidOCR, Cnam-LMSSC/wav2vec2-french-phonemizer and faster-whisper.
