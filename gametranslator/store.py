"""Everything the app remembers: games, lines, saved words, the French story and the settings."""
import json
import os
import sqlite3
import threading
from pathlib import Path

HOME = Path(os.environ["LOCALAPPDATA"]) / "game-translator"
SOUNDS = HOME / "sounds"

_SCHEMA = """
create table if not exists games (id integer primary key, exe text unique, title text, remind integer default 5,
    played text default current_timestamp);
create table if not exists lines (id integer primary key, game integer, text text, at text default current_timestamp,
    unique (game, text));
create table if not exists words (id integer primary key, game integer, phrase text, es text, why text, dict text,
    sentence text, sentence_es text, score integer, anki integer default 0, at text default current_timestamp,
    unique (game, phrase));
create table if not exists story (id integer primary key, game integer, text text, original text, line integer,
    at text default current_timestamp);
create table if not exists settings (key text primary key, value text);
create table if not exists cache (key text primary key, value text);
"""
DEFAULTS = {"key": "F8", "voice": "Denise", "mic": True, "device": "", "mute": True, "pause": True}


class Store:
    def __init__(self, path=HOME / "app.db"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(_SCHEMA)
        self.lock = threading.Lock()

    def run(self, sql, *values):
        with self.lock:
            return [dict(row) for row in self.db.execute(sql, values).fetchall()]

    # games and lines
    def game(self, exe, title):
        self.run("insert into games (exe, title) values (?, ?) on conflict (exe) do update set title = excluded.title,"
                 " played = current_timestamp", exe, title or exe)
        return self.run("select * from games where exe = ?", exe)[0]

    def last_game(self):
        return next(iter(self.run("select * from games order by played desc, id desc limit 1")), None)

    def set_remind(self, game, count):
        self.run("update games set remind = ? where id = ?", max(0, int(count)), game)

    def add_line(self, game, text):
        self.run("insert or ignore into lines (game, text) values (?, ?)", game, text)

    def recent_lines(self, game, count=6):
        return [r["text"] for r in self.run("select text from lines where game = ? order by id desc limit ?",
                                            game, count)][::-1]

    def new_lines(self, game):
        """Lines since the last story text. The reminder counts these."""
        return self.run("select count(*) as n from lines where game = ?1 and id > coalesce("
                        "(select max(line) from story where game = ?1), 0)", game)[0]["n"]

    # story
    def add_story(self, game, text, original):
        self.run("insert into story (game, text, original, line) values (?1, ?2, ?3,"
                 " (select coalesce(max(id), 0) from lines where game = ?1))", game, text, original)

    def story(self, game):
        return self.run("select id, text, date(at, 'localtime') as day from story where game = ? and text != ''"
                        " order by id desc", game)

    def remove_story(self, item):
        # empty the text but keep the row, so removed text does not bring the reminder back
        self.run("update story set text = '', original = '' where id = ?", item)

    # words
    def save_word(self, game, word):
        self.run("insert into words (game, phrase, es, why, dict, sentence, sentence_es, score)"
                 " values (?, ?, ?, ?, ?, ?, ?, ?) on conflict (game, phrase) do nothing",
                 game, *(word.get(k) for k in ("phrase", "es", "why", "dict", "sentence", "sentence_es", "score")))

    def words(self, game):
        return self.run("select * from words where game = ? order by score is not null, score, id desc", game)

    def remove_word(self, item):
        self.run("delete from words where id = ?", item)

    def set_score(self, game, phrase, score):
        self.run("update words set score = max(coalesce(score, 0), ?) where game = ? and phrase = ?", score, game, phrase)

    def unsent_words(self):
        return self.run("select words.*, games.title from words join games on games.id = words.game where anki = 0")

    def mark_sent(self, item):
        self.run("update words set anki = 1 where id = ?", item)

    # settings and cache
    def settings(self):
        return DEFAULTS | {r["key"]: json.loads(r["value"]) for r in self.run("select * from settings")}

    def set(self, key, value):
        self.run("insert or replace into settings values (?, ?)", key, json.dumps(value))

    def cached(self, key):
        found = self.run("select value from cache where key = ?", key)
        return json.loads(found[0]["value"]) if found else None

    def keep(self, key, value):
        self.run("insert or replace into cache values (?, ?)", key, json.dumps(value, ensure_ascii=False))
