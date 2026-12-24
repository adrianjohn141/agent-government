"""The page and its small API. Answers only to this Mac."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PAGE = Path(__file__).parent.parent / "page"
FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "text/javascript"),
         "/chart.js": ("chart.js", "text/javascript")}
MAX_BODY = 10_000
SAFETY = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
}


def _number(query: dict, name: str) -> int | None:
    text = query.get(name, [""])[0]
    return int(text) if text.isascii() and text.isdigit() and len(text) < 12 else None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, *_):
        """Keep the terminal quiet; the page asks for news every second."""

    def _send(self, code: int, body: bytes, kind: str):
        self.send_response(code)
        for name, value in {**SAFETY, "Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code=200):
        self._send(code, json.dumps(data).encode(), "application/json")

    def _refuse(self, code, message):
        self.close_connection = True
        self._json({"error": message}, code)

    def _is_from_here(self) -> bool:
        """Blocks other websites from reading or steering the town through your browser."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def do_GET(self):
        if not self._is_from_here():
            return self._refuse(403, "Open this page from this Mac.")
        url = urlparse(self.path)
        if url.path in FILES:
            name, kind = FILES[url.path]
            return self._send(200, (PAGE / name).read_bytes(), kind)
        read = {"/api/live": self._live, "/api/day": self._day, "/api/progress": self._progress,
                "/api/recap": self._recap}.get(url.path)
        if read is None:
            return self._refuse(404, "There is nothing here.")
        record = self.server.open_record()
        try:
            result = read(record, parse_qs(url.query))
        finally:
            record.close()
        return self._json(result) if result is not None else self._refuse(404, "That day has not happened.")

    def _live(self, record, _):
        return {"status": self.server.loop.status, "paused": record.is_paused(), "last_day": record.last_day(), "finished_day": record.finished_day(),
                "file": record.path.name,
                "backup": self.server.loop.backup,
                "news_version": record.news_version(),
                "waiting": record.waiting_notices()}

    def _day(self, record, query):
        day = record.day(_number(query, "day"))
        return day and {**day, "first_event": record.first_event(day["day"]),
                        "events": record.events_of(day["day"], _number(query, "after") or 0)}

    def _progress(self, record, _):
        return {"history": record.history(), "highlights": record.highlights(), "headlines": record.headlines(),
                "past": record.past_townsfolk()}

    def _recap(self, record, query):
        return record.recap(_number(query, "since") or 0)

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        if not self._is_from_here():
            return self._refuse(403, "Only this page can do that.")
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._refuse(415, "Send JSON.")
        if not (length.isascii() and length.isdigit()) or int(length) > MAX_BODY:
            return self._refuse(413, "That is too long.")
        try:
            body = json.loads(self.rfile.read(int(length)))
            if not isinstance(body, dict):
                raise ValueError("Send a JSON object.")
            record = self.server.open_record()
            try:
                return self._act(record, body)
            finally:
                record.close()
        except ValueError as error:
            return self._refuse(400, str(error))

    def _act(self, record, body):
        path = urlparse(self.path).path
        if path == "/api/announce" and isinstance(body.get("text"), str):
            record.post_notice(body["text"])
        elif path == "/api/pause" and isinstance(body.get("paused"), bool):
            record.set_paused(body["paused"])
        else:
            return self._refuse(404, "There is no such action.")
        return self._json({"ok": True})


class TownServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, loop, open_record):
        super().__init__(("127.0.0.1", port), Handler)
        self.loop, self.open_record = loop, open_record
