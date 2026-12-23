"""TB-001 local farm. One offline endpoint, no exchange or Telegram adapter."""

import argparse
import json
import re
import sqlite3
import webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dry_run import CONFIG, DB, EXAMPLES, QUERY, ROOT
from tradebot_mvp.config import load_config
from tradebot_mvp.journal import Journal
from tradebot_mvp.parser import parse_envelope
from tradebot_mvp.service import OfflineSignalService

DIST = ROOT / "apps" / "bot-farm-ui" / "dist"
API = "/api/v1/dry-run"
ROUTES = {"/", "/index.html", "/dry-run", "/test-lab", "/risk", "/releases",
          "/reviews", "/events", "/notifications", "/builds", "/docs"}
MIME = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
        ".png": "image/png", ".woff2": "font/woff2", ".html": "text/html"}
NUMBERS = ("entry", "stop", "quantity", "notional", "risk_amount", "risk_budget")


class Conflict(Exception):
    pass


def decision(row):
    """Expose only display fields from a committed, simulated decision."""
    if row is None or row["source"] not in ("scalping", "intraday"):
        raise ValueError
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", row["timestamp"]):
        raise ValueError
    if not re.fullmatch("[A-Z_]{1,64}", row["reason"]):
        raise ValueError
    data = {field: row[field] for field in ("timestamp", "source", "disposition", "reason")}
    if row["disposition"] == "rejected" and row["intent_id"] is None:
        return {**data, "plan": None}
    if (row["disposition"], row["stage"], row["simulated"], row["symbol"],
            row["order_type"]) != ("accepted", "OFFLINE_SIMULATION", 1, "BTCUSDT", "LIMIT"):
        raise ValueError
    plan = {field: row[field + "_text"] for field in NUMBERS}
    if row["side"] not in ("LONG", "SHORT") or not all(
        re.fullmatch(r"[0-9]{1,50}(?:\.[0-9]{1,50})?", number) for number in plan.values()
    ):
        raise ValueError
    plan.update({key: row[key] for key in ("symbol", "side", "order_type")})
    return {**data, "plan": plan}


def snapshot(db, example=None):
    config = load_config(CONFIG)
    for path in (db.parent, db, Path(str(db) + "-wal"), Path(str(db) + "-shm"),
                 Path(str(db) + "-journal")):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise OSError
    data = dict(events=0, plans=0, history=[], result=None, disposition=None)
    if example is not None:
        db.parent.mkdir(exist_ok=True, mode=0o700)
        with Journal(db, config.fingerprint) as journal:
            source, number, time, text = EXAMPLES[example]
            event = parse_envelope({
                "source": source.value, "channel_id": config.channel_for(source),
                "message_id": number, "revision": 0, "timestamp": f"2026-07-24T{time}:00Z",
                "text": text,
            })
            outcome = OfflineSignalService(config, journal).process_event(event)
            if outcome.disposition == "conflict":
                raise Conflict
            data["disposition"] = outcome.disposition
    else:
        try:
            db.stat()
        except FileNotFoundError:
            return data
    # One consistent, read-only snapshot for result, history and counters.
    with closing(sqlite3.connect(db.absolute().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        fingerprint = conn.execute("SELECT value FROM metadata WHERE key='config_fingerprint'").fetchone()
        if not fingerprint or fingerprint[0] != config.fingerprint:
            raise ValueError
        if example is not None:
            data["result"] = decision(conn.execute(
                QUERY + " WHERE (e.source, e.channel_key, e.message_id, e.revision) = (?, ?, ?, ?)"
                " AND e.payload_hash = ?", (*event.db_identity, event.payload_hash)
            ).fetchone())
        data["history"] = [decision(row) for row in conn.execute(
            QUERY + " ORDER BY e.rowid DESC LIMIT 100"
        )]
        data["events"] = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        data["plans"] = conn.execute("SELECT COUNT(*) FROM intents").fetchone()[0]
    return data


def dict_no_duplicates(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


class FarmHandler(BaseHTTPRequestHandler):
    timeout = 8

    def log_message(self, *args):
        pass  # Never log client input, request paths or headers.

    def reply(self, status, body, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; "
                         "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
                         "form-action 'none'; base-uri 'none'; object-src 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        self.reply(code, b'{"error":"REQUEST_REJECTED"}')

    def allowed(self):
        host = "127.0.0.1:" + str(self.server.server_port)
        origins = self.headers.get_all("Origin", [])
        return self.headers.get_all("Host") == [host] and (
            origins == ["http://" + host] or (self.command == "GET" and not origins)
        )

    def api(self, example=None):
        try:
            body = json.dumps(snapshot(self.server.db, example)).encode()
        except Conflict:
            return self.reply(409, b'{"error":"EVENT_IDENTITY_CONFLICT"}')
        except (OSError, sqlite3.Error, ValueError, TypeError, RuntimeError, KeyError):
            return self.reply(503, b'{"error":"JOURNAL_UNAVAILABLE"}')
        self.reply(200, body)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == API:
            return self.api()
        page = self.path.partition("?")[0]
        if page in ROUTES or re.fullmatch(r"/bots/[a-zA-Z0-9-]+", page):
            file = DIST / "index.html"
        elif re.fullmatch(r"/assets/[a-zA-Z0-9_-]+\.(js|css|svg|png|woff2)", page):
            file = DIST / page[1:]
        else:
            return self.send_error(404)
        try:
            if file.resolve(strict=True) != file or not file.is_file():
                return self.send_error(404)
            self.reply(200, file.read_bytes(), MIME[file.suffix])
        except OSError:
            self.send_error(404)

    def do_POST(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path != API:
            return self.send_error(404)
        if self.headers.get_all("Content-Type") != ["application/json"]:
            return self.send_error(415)
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers
                or len(lengths) != 1 or not re.fullmatch("[0-9]{1,3}", lengths[0])):
            return self.send_error(400)
        size = int(lengths[0])
        if size > 128:
            return self.send_error(413)
        try:
            body = self.rfile.read(size)
        except OSError:
            return self.send_error(400)
        try:
            request = json.loads(body.decode("utf-8"), object_pairs_hook=dict_no_duplicates)
        except ValueError:
            return self.send_error(400)
        if (len(body) != size or not isinstance(request, dict) or set(request) != {"example"}
                or request["example"] not in ("1", "2", "3")):
            return self.send_error(400)
        self.api(request["example"])


def make_server(port=8765, db=DB):
    server = ThreadingHTTPServer(("127.0.0.1", port), FarmHandler)
    server.db = Path(db)
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not (DIST / "index.html").is_file():
        raise SystemExit("Build the UI first: cd apps/bot-farm-ui && npm ci && npm run build")
    try:
        with make_server() as server:
            url = f"http://127.0.0.1:{server.server_port}/dry-run"
            print(f"TB-001 DRY_RUN · {url} · Ctrl+C для остановки", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError:
        raise SystemExit("Не удалось запустить локальную ферму. Проверьте порт 8765.") from None


if __name__ == "__main__":
    main()
