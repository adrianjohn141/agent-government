"""Saves everything to one SQLite file. The town writes it, the page reads it."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from town.agents_file import write_files
from town.work import DayReport
from town.world import town_from_dict, town_to_dict

DB_PATH = Path(__file__).parent.parent / "data" / "government.db"
MAX_NOTICE_LENGTH = 500
NOTICES_AT_ONCE = 3          # the rest wait for the next turn, so a pile of them cannot swamp the town
DEATHS_SHOWN = 3
RECAP_LINES = 12
LAST_DAYS = 5                # how far back the page explains a death or banishment
BIG_NEWS = ("law", "election", "recall", "death", "arrival", "verdict", "home", "birth")
FIGHTS = ("trial", "rally", "accusation", "defiance", "theft", "refusal")     # worst first, to pick the biggest one
DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
SECRET_FIELDS = ("planned", "coming")
BACKUPS_KEPT = 14
TABLES = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK (id = 1), town TEXT);
CREATE TABLE IF NOT EXISTS days(day INTEGER PRIMARY KEY, done INTEGER, season TEXT, headline TEXT, town TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, at TEXT, kind TEXT, speaker TEXT,
  text TEXT, data TEXT, private INTEGER);
CREATE INDEX IF NOT EXISTS events_by_day ON events(day);
CREATE INDEX IF NOT EXISTS events_by_kind ON events(kind, id);
CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY AUTOINCREMENT, posted TEXT, text TEXT, read_day INTEGER);
CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def snapshot(town) -> dict:
    """The town as the page shows it: no diaries (they are events) and none of the clerk's plans."""
    data = {k: v for k, v in town_to_dict(town).items() if k not in SECRET_FIELDS and k not in ("topics", "seed", "evenings", "lineage")}
    people = [{k: v for k, v in person.items() if k not in ("diary", "story")} for person in data["people"]]
    today = sum(day == town.day for _, _, day, _ in town.dead)      # all of today's, which are not in the saved town yet
    return {**data, "people": people, "dead": data["dead"][-max(DEATHS_SHOWN, today):]}


class Record:
    def __init__(self, path=DB_PATH):
        self.path = Path(path)
        self.agents_folder = None if path == ":memory:" else Path(path).with_name(f"{Path(path).stem}-agents")
        self.db = sqlite3.connect(path, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(TABLES)

    def close(self):
        self.db.close()

    def back_up(self, today: str) -> Path | None:
        """Copy the whole town once a day, and keep the last two weeks. `today` is like 2026-12-24."""
        if self.agents_folder is None:      # a town that lives only in memory
            return None
        folder = self.path.parent / "backups"
        copy = folder / f"{self.path.stem}-{today}.db"
        if not copy.exists():
            folder.mkdir(exist_ok=True)
            for left_over in folder.glob(f"{self.path.stem}-{DATE}.unfinished*"):
                left_over.unlink()
            unfinished = copy.with_suffix(".unfinished")
            with closing(sqlite3.connect(unfinished)) as target:
                self.db.backup(target)
            unfinished.replace(copy)        # so a half-made copy never looks like a good one
            for old in sorted(folder.glob(f"{self.path.stem}-{DATE}.db"))[:-BACKUPS_KEPT]:
                old.unlink()
        return copy

    def _write(self, sql, values=()):
        with self.db:
            return self.db.execute(sql, values).lastrowid

    def _rows(self, sql, values=()):
        return [dict(row) for row in self.db.execute(sql, values)]

    # --- the town ---

    def load_town(self, fresh):
        """The town after its last complete day, or `fresh()` if this is the first run."""
        row = self.db.execute("SELECT town FROM state").fetchone()
        if row:
            return town_from_dict(json.loads(row["town"]))
        town = fresh()
        with self.db:
            self.db.execute("INSERT INTO state VALUES(1, ?)", (json.dumps(town_to_dict(town)),))
            self.db.execute("INSERT INTO days VALUES(0, 1, 'spring', 'The town begins.', ?)", (json.dumps(snapshot(town)),))
        self._write_agents_files(town)
        return town

    def _write_agents_files(self, town, died=()):
        if self.agents_folder:
            write_files(self.agents_folder, town.people, died)

    def begin_day(self, day: int):
        """Clear anything left over from a day that was cut short, and put its notices back on the board."""
        with self.db:
            self.db.execute("DELETE FROM events WHERE day >= ?", (day,))
            self.db.execute("DELETE FROM days WHERE day >= ?", (day,))
            self.db.execute("UPDATE notices SET read_day = NULL WHERE read_day >= ?", (day,))

    def show_day(self, town, season: str):
        self._write("INSERT OR REPLACE INTO days VALUES(?, 0, ?, '', ?)", (town.day, season, json.dumps(snapshot(town))))

    def finish_day(self, town, headline: str, died=()):
        with self.db:
            self.db.execute("UPDATE days SET done = 1, headline = ?, town = ? WHERE day = ?",
                            (headline, json.dumps(snapshot(town)), town.day))
            self.db.execute("UPDATE state SET town = ?", (json.dumps(town_to_dict(town)),))
        self._write_agents_files(town, died)

    def event(self, day, kind, speaker, text, data=None, private=False):
        self._write("INSERT INTO events(day, at, kind, speaker, text, data, private) VALUES(?,?,?,?,?,?,?)",
                    (day, _now(), kind, speaker, text, json.dumps(data), int(private)))

    # --- announcements ---

    def post_notice(self, text: str) -> int:
        clean = " ".join(text.split())
        if not clean:
            raise ValueError("The announcement is empty.")
        if len(clean) > MAX_NOTICE_LENGTH:
            raise ValueError(f"Keep announcements under {MAX_NOTICE_LENGTH} characters.")
        return self._write("INSERT INTO notices(posted, text) VALUES(?, ?)", (_now(), clean))

    def take_notices(self, day: int) -> list:
        rows = self._rows("SELECT id, text FROM notices WHERE read_day IS NULL ORDER BY id LIMIT ?", (NOTICES_AT_ONCE,))
        with self.db:
            self.db.executemany("UPDATE notices SET read_day = ? WHERE id = ?", [(day, r["id"]) for r in rows])
        return [r["text"] for r in rows]

    def waiting_notices(self) -> list:
        return self._rows("SELECT id, posted, text FROM notices WHERE read_day IS NULL ORDER BY id")

    # --- settings ---

    def set_paused(self, paused: bool):
        self._write("INSERT OR REPLACE INTO settings VALUES('paused', ?)", (str(int(paused)),))

    def is_paused(self) -> bool:
        row = self.db.execute("SELECT value FROM settings WHERE name = 'paused'").fetchone()
        return bool(row and row["value"] == "1")

    # --- reading, for the page ---

    def day(self, number: int | None = None) -> dict | None:
        rows = self._rows("SELECT * FROM days WHERE day = COALESCE(?, (SELECT MAX(day) FROM days))", (number,))
        return {**rows[0], "town": json.loads(rows[0]["town"])} if rows else None

    def last_day(self) -> int:
        return self.db.execute("SELECT COALESCE(MAX(day), 0) FROM days").fetchone()[0]

    def finished_day(self) -> int:
        return self.db.execute("SELECT COALESCE(MAX(day), 0) FROM days WHERE done = 1").fetchone()[0]

    def events_of(self, day: int, after: int = 0) -> list:
        return [{**e, "data": json.loads(e["data"])} for e in
                self._rows("SELECT * FROM events WHERE day = ? AND id > ? ORDER BY id", (day, after))]

    def first_event(self, day: int) -> int:
        """Changes if the day was started again, so the page knows to redraw it."""
        return self.db.execute("SELECT COALESCE(MIN(id), 0) FROM events WHERE day = ?", (day,)).fetchone()[0]

    def highlights(self, limit: int = 40) -> list:
        return self._rows("SELECT day, kind, speaker, text FROM events WHERE kind IN (SELECT value FROM json_each(?)) "
                          "ORDER BY id DESC LIMIT ?", (json.dumps(BIG_NEWS), limit))

    def recap(self, since: int) -> dict:
        """What happened on the finished days after day `since`: the big news, the headlines and the worst fight."""
        last = self.finished_day()
        between = ("SELECT day, kind, text FROM events WHERE day > ? AND day <= ? "
                   "AND kind IN (SELECT value FROM json_each(?)) ORDER BY id")
        news = self._rows(between, (since, last, json.dumps(BIG_NEWS)))
        fights = self._rows(between, (since, last, json.dumps(FIGHTS)))[::-1]       # the latest of equals wins
        headlines = self._rows("SELECT day, headline FROM days WHERE done = 1 AND day > ? AND day <= ? ORDER BY day DESC LIMIT 10",
                               (since, last))
        return {"since": since, "last": last, "counts": {kind: sum(n["kind"] == kind for n in news) for kind in BIG_NEWS},
                "news": news[-RECAP_LINES:], "headlines": headlines,
                "fight": min(fights, key=lambda f: FIGHTS.index(f["kind"]), default=None)}

    def news_version(self) -> str:
        """Changes whenever the charts, headlines or big news on the page are out of date."""
        done = self.db.execute("SELECT MAX(day) FROM days WHERE done = 1").fetchone()[0]
        newest = self.db.execute("SELECT MAX(id) FROM events WHERE kind IN (SELECT value FROM json_each(?))",
                                 (json.dumps(BIG_NEWS),)).fetchone()[0]
        return f"{done}-{newest}"

    def headlines(self, limit: int = 30) -> list:
        return self._rows("SELECT day, season, headline FROM days WHERE done = 1 ORDER BY day DESC LIMIT ?", (limit,))

    def past_townsfolk(self, limit: int = 100) -> dict:
        """Who died or was banished, newest first, with their last few days. Names are never reused, so a name is one person."""
        saved = self.db.execute("SELECT town FROM state").fetchone()
        today = self.day()
        # the saved town knows everyone up to the last finished day; today's snapshot adds any since
        towns = [town for town in (saved and json.loads(saved["town"]), today and today["town"]) if town]
        left = {name: (name, day, "banished", self._charge(name, day)) for town in towns for name, day in town.get("gone", ())}
        left |= {name: (name, day, "died", cause) for town in towns for name, _, day, cause in town["dead"]}
        newest = sorted(left.values(), key=lambda one: one[1])[::-1]
        jobs = {name: job for town in towns for name, job, _, _ in town["dead"]}
        return {"total": len(newest), "people": [self._past(*one, jobs.get(one[0])) for one in newest[:limit]]}

    def _charge(self, name, day) -> str:
        """What the town said when it banished them, such as "8 of 13 say Wren is guilty of theft"."""
        rows = self._rows("SELECT text, data FROM events WHERE day = ? AND kind = 'verdict' ORDER BY id DESC", (day,))
        return next((row["text"].split(". ")[0] for row in rows if (json.loads(row["data"]) or [""])[0] == name), "")

    def _past(self, name, day, fate, cause, job) -> dict:
        before = self.day(day - 1)
        person = next((p for p in before["town"]["people"] if p["name"] == name), {}) if before else {}
        rows = self._rows("SELECT day, data FROM events WHERE day BETWEEN ? AND ? AND kind = 'work' ORDER BY id",
                          (day - LAST_DAYS + 1, day))
        def told(report):
            text = DayReport(**report).text().removeprefix(f"{name} ")
            return text[:1].upper() + text[1:]
        last = [{"day": row["day"], "text": told(report)}
                for row in rows for report in json.loads(row["data"]) or [] if report["name"] == name]
        return {"name": name, "job": job or person.get("job", ""), "arrived": person.get("arrived", day), "day": day,
                "fate": fate, "cause": cause, "last_days": last}

    def history(self, points: int = 300) -> list:
        """Item and health totals for up to `points` complete days, evenly spread, always with the latest."""
        last = self.finished_day()
        step = last // points + 1
        rows = self._rows("SELECT day, town FROM days WHERE done = 1 AND (day % ? = 0 OR day = ?) ORDER BY day", (step, last))
        result = []
        for row in rows:
            town = json.loads(row["town"])
            result.append({"day": row["day"], "store": town["store"],
                           "people": {p["name"]: {**p["items"], "health": p["health"]} for p in town["people"]}})
        return result
