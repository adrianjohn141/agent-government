"""Keeps the days coming until it is told to stop. Waits politely if paused or if the model goes away."""
import sqlite3
import threading
import traceback
from datetime import date

from town.brain import ModelAsleep, ask as ask_model
from town.day import Day
from town.people import starting_town
from town.record import Record

RETRY_SECONDS = 10


class Stopped(Exception):
    pass


class TownLoop(threading.Thread):
    def __init__(self, open_record=Record, ask=ask_model, wake_model=lambda: None, last_day=None):
        super().__init__(name="town", daemon=True)
        self.open_record, self.ask_model, self.wake_model, self.last_day = open_record, ask, wake_model, last_day
        self.stopping = threading.Event()
        self.status = {"state": "starting", "detail": ""}
        self.record = None
        self.backup = {"last": None, "error": ""}

    def _set(self, state, detail=""):
        self.status = {"state": state, "detail": detail}

    def _rest(self, seconds):
        if self.stopping.wait(seconds):
            raise Stopped

    def _ask(self, *args):
        """Ask the model, but first respect pause and stop. If the model is away, keep trying for ever."""
        while True:
            while self.record.is_paused():
                self._set("paused")
                self._rest(0.5)
            self._rest(0)
            try:
                self._set("running")
                return self.ask_model(*args)
            except ModelAsleep as error:
                self._set("waiting", f"{error}. Trying again every {RETRY_SECONDS} seconds.")
                self.wake_model()
                self._rest(RETRY_SECONDS)

    def _back_up(self):
        """A backup that fails must be seen on the page, but must not stop the town."""
        try:
            copy = self.record.back_up(date.today().isoformat())
            self.backup = {"last": copy and copy.name, "error": ""}
        except (OSError, sqlite3.Error) as error:
            print(f"Could not back up the town: {error}", flush=True)
            self.backup = {**self.backup, "error": str(error)}

    def run(self):
        self.record = self.open_record()
        try:
            town = self.record.load_town(starting_town)
            self._back_up()
            while self.last_day is None or town.day < self.last_day:
                town = Day(town, self.record, self._ask).live()
                print(f"Day {town.day} done. {len(town.people)} people, law: {town.law.title}", flush=True)
                self._back_up()
            self._set("finished", f"Reached day {town.day}.")
        except Stopped:
            self._set("stopped")
        except Exception as error:      # the thread's last line of defence: show it on the page, never hide it
            traceback.print_exc()
            self._set("broken", f"{type(error).__name__}: {error}")
        finally:
            self.record.close()

    def stop(self):
        self.stopping.set()
