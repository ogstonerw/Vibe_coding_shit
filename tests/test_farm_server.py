"""TB-001 farm API contract. Only ephemeral loopback and synthetic data."""

import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import farm_server as farm


class FarmTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "test data" / "state.sqlite3"
        self.server = farm.make_server(0, self.db)
        self.addCleanup(self.server.server_close)
        self.host, self.port = self.server.server_address
        self.assertEqual(self.host, "127.0.0.1")
        self.origin = f"http://{self.host}:{self.port}"
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)

    def request(self, status=200, *, path=farm.API, body=None, headers=None):
        with closing(http.client.HTTPConnection(self.host, self.port, timeout=5)) as client:
            client.request("GET" if body is None else "POST", path, body, headers or {})
            response = client.getresponse()
            raw = response.read()
            self.assertEqual(response.status, status)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
            if response.getheader("Content-Type").startswith("text/"):
                return raw
            for forbidden in (b"payload_hash", b"channel", b"-100000000000", b"ENTRY ", b"RISK "):
                self.assertNotIn(forbidden, raw)
            return json.loads(raw)

    def post(self, key, status=200):
        return self.request(status, body=json.dumps({"example": key}), headers={
            "Origin": self.origin, "Content-Type": "application/json",
        })

    def test_api_round_trip(self):
        self.assertEqual(self.request()["events"], 0)
        self.assertFalse(self.db.exists())
        first = self.post("1")
        self.assertEqual(first["disposition"], "accepted")
        self.assertEqual(first["result"]["plan"], {
            "symbol": "BTCUSDT", "side": "LONG", "order_type": "LIMIT",
            "entry": "94700", "stop": "92900", "quantity": "0.012",
            "notional": "1136.4", "risk_amount": "22.2", "risk_budget": "22.5",
        })
        self.assertEqual(self.post("1"), {**first, "disposition": "duplicate"})
        rejected = self.post("3")
        self.assertEqual(rejected["result"]["reason"], "MISSING_STOP")
        self.assertIsNone(rejected["result"]["plan"])
        self.assertEqual(self.post("3"), {**rejected, "disposition": "duplicate"})
        short = self.post("2")
        self.assertEqual(short["result"]["plan"]["quantity"], "0.062")
        saved = self.request()
        self.assertIsNone(saved["result"])
        self.assertEqual((saved["events"], saved["plans"]), (3, 2))
        self.assertEqual(saved["history"], [x["result"] for x in (short, rejected, first)])

    def test_closed_request_contract(self):
        valid = {"Origin": self.origin, "Content-Type": "application/json"}
        body = '{"example":"1"}'
        for status, headers in (
            (403, {"Content-Type": "application/json"}),
            (403, {**valid, "Origin": "https://example.invalid"}),
            (403, {**valid, "Host": "example.invalid"}),
            (415, {**valid, "Content-Type": "text/plain"}),
            (400, {**valid, "Transfer-Encoding": "chunked"}),
        ):
            self.request(status, headers=headers, body=body)
        self.request(413, headers=valid, body=" " * 129)
        for malformed in (b"\xff", "null", '{"example":1}', '{"example":"4"}',
                          '{"example":"1","example":"2"}', '{"example":"1","live":true}'):
            self.request(400, headers=valid, body=malformed)
        self.request(403, headers={"Origin": "null"})
        self.request(404, path="/api/v1/live", headers=valid, body=body)
        self.assertFalse(self.db.exists())

    def test_conflict_and_unavailable_journal(self):
        self.post("1")
        with closing(sqlite3.connect(self.db, isolation_level=None)) as conn:
            conn.execute("UPDATE events SET payload_hash=?", ("0" * 64,))
            self.assertEqual(self.post("1", 409), {"error": "EVENT_IDENTITY_CONFLICT"})
            conn.execute("UPDATE metadata SET value='different'")
            self.assertEqual(self.request(503), {"error": "JOURNAL_UNAVAILABLE"})
            self.assertEqual(self.post("2", 503), {"error": "JOURNAL_UNAVAILABLE"})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM intents").fetchone()[0], 1)

    def test_static_paths(self):
        dist = self.root / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_bytes(b"fixture")
        (dist / "assets" / "ui-12.js").write_bytes(b"void 0")
        with patch.object(farm, "DIST", dist.resolve()):
            self.assertEqual(self.request(path="/dry-run"), b"fixture")
            self.assertEqual(self.request(path="/assets/ui-12.js"), b"void 0")
            for path in ("/data/dry_run.sqlite3", "/assets/../index.html",
                         "/assets/%2e%2e/farm_server.py", "/assets/secrets.json"):
                self.request(404, path=path)
