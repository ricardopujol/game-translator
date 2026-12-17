# game-translator

A Windows app for learning French with games. It freezes the game screen, explains any word or idiom in Spanish,
speaks it in French, scores your pronunciation, and corrects the story that you tell in French.

For personal use: it calls Claude through the `claude` command and its own login.

## Start
1. Install [uv](https://docs.astral.sh/uv/) and Claude Code, and log in to Claude Code.
2. Open `Juegos en francés.cmd`. The first start installs the packages and downloads the models (several GB).
3. Put the game in borderless window mode, and press F8.

| Key or action | Result |
|---|---|
| F8 | Freezes the picture, mutes and pauses the game. Press it again to go back (change the key in Ajustes) |
| Click a word | Explains the word, or the full expression around it |
| Drag over words | Explains exactly that phrase |

## Anki
Install Anki and the AnkiConnect add-on (code 2055492159). Saved words then go to the deck "Juegos en francés".

## Data
Everything is in `%LOCALAPPDATA%\game-translator`: `app.db`, the sounds, the dictionary and `app.log`.
The microphone sound stays on the computer. The text goes to Claude, and each phrase that you hear goes to Microsoft's voice service.

## Check
`uv run python check.py`

## Sources
Dictionary: FreeDict / WikDict fra-spa (Wiktionary), CC BY-SA 4.0. Fonts: Alegreya and Alegreya Sans, SIL OFL.
Voices: edge-tts, Kokoro. Models: RapidOCR, Cnam-LMSSC/wav2vec2-french-phonemizer, faster-whisper.
