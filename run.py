"""Run the town for ever and show it at http://127.0.0.1:8750. Press Ctrl-C to stop; it carries on next time."""
import argparse
import fcntl
import signal
import subprocess
import sys
from functools import partial
from pathlib import Path

from town.loop import TownLoop
from town.model_server import ModelServer
from town.record import DB_PATH, Record
from town.web import TownServer


def main() -> int:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=8750)
    options.add_argument("--days", type=int, help="stop after this day number")
    options.add_argument("--db", type=Path, default=DB_PATH, help="use a different town file")
    options.add_argument("--keep-awake", action="store_true", help="stop the Mac from sleeping while this runs")
    args = options.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    lock = open(f"{args.db}.lock", "w", encoding="utf-8")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("This town is already running in another window.", file=sys.stderr)
        return 1
    model, open_record = ModelServer(), partial(Record, args.db)
    loop = TownLoop(open_record, wake_model=model.wake, last_day=args.days)
    try:
        server = TownServer(args.port, loop, open_record)
    except OSError as error:
        print(f"Port {args.port} is busy ({error}). Try --port 8751.", file=sys.stderr)
        return 1
    awake = subprocess.Popen(["/usr/bin/caffeinate", "-i"]) if args.keep_awake else None
    for way_to_stop in (signal.SIGTERM, signal.SIGHUP):      # SIGHUP: the Terminal window was closed
        signal.signal(way_to_stop, signal.default_int_handler)
    print(f"The town is at http://127.0.0.1:{args.port}  (Ctrl-C to stop)", flush=True)
    loop.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping. A day that was cut short starts again next time.", flush=True)
    finally:
        server.server_close()
        loop.stop()
        loop.join(timeout=130)
        model.put_away()
        if awake:
            awake.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
