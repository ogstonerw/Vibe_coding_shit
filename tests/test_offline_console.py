"""TB-001 CON-AC-1..4. Run each console session in a fresh offline process."""

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = """
import sys
from pathlib import Path

def offline(event, args):
    if event.startswith("socket."):
        raise AssertionError("Unexpected network operation")

sys.addaudithook(offline)
import dry_run
dry_run.DB = Path(sys.argv[1])
raise SystemExit(dry_run.main(sys.argv[2:]))
"""


class OfflineConsoleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test data" / "journal.sqlite3"

    def console(self, command, keys="", expected=0):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", RUN, str(self.db), command],
            cwd=ROOT,
            env={k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ},
            input=keys,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        self.assertIn("DRY_RUN", result.stdout)
        self.assertIn("Реальные ордера отключены", result.stdout)
        self.assertNotIn("-100000000000", result.stdout)
        self.assertNotIn("RISK 0.5%", result.stdout)
        self.assertNotIn("РИСК 1/3", result.stdout)
        return result.stdout

    def counts(self):
        self.assertTrue(self.db.is_file())
        db = sqlite3.connect(self.db)
        try:
            return db.execute(
                "SELECT (SELECT count(*) FROM events), (SELECT count(*) FROM setups), "
                "(SELECT count(*) FROM intents), (SELECT count(*) FROM journal_events)"
            ).fetchone()
        finally:
            db.close()

    def test_demo_restart_and_duplicate(self):
        demo = self.console("demo")
        self.assertIn("Уже обработан", demo)
        self.assertEqual(self.counts(), (2, 1, 1, 2))
        history = self.console("history")
        for output in (demo, history):
            for value in ("BTCUSDT LONG LIMIT", "94700", "92900", "0.012 BTC",
                          "1136.4 USDT", "22.2 из 22.5 USDT", "MISSING_STOP"):
                self.assertIn(value, output)
        self.assertEqual(history.count("BTCUSDT LONG LIMIT"), 1)
        self.console("demo")
        self.assertEqual(self.counts(), (2, 1, 1, 2))
        print("\nSynthetic DRY_RUN\n", demo, "\nRestart\n", history)

    def test_menu_short_and_history(self):
        output = self.console("menu", "2\n4\n0\n")
        self.assertEqual(output.count("BTCUSDT SHORT LIMIT"), 2)
        self.assertIn("0.062 BTC", output)
        self.assertIn("127.1 из 127.5 USDT", output)
        self.assertEqual(self.counts(), (1, 1, 1, 1))

    def test_missing_stop_never_shows_a_plan(self):
        output = self.console("menu", "3\n0\n")
        self.assertIn("MISSING_STOP", output)
        self.assertNotIn("BTCUSDT LONG LIMIT", output)
        self.assertEqual(self.counts(), (1, 0, 0, 1))

    def test_conflict_never_redisplays_stale_plan(self):
        self.console("menu", "1\n0\n")
        db = sqlite3.connect(self.db)
        try:
            db.execute("UPDATE events SET payload_hash = ?", ("0" * 64,))
            db.commit()
        finally:
            db.close()
        output = self.console("demo", expected=2)
        self.assertIn("EVENT_IDENTITY_CONFLICT", output)
        self.assertNotIn("BTCUSDT LONG LIMIT", output)
        self.assertEqual(self.counts(), (1, 1, 1, 1))

    def test_database_failure(self):
        self.db.mkdir(parents=True)
        output = self.console("demo", expected=2)
        self.assertIn("Остановка", output)
        self.assertNotIn("BTCUSDT LONG LIMIT", output)
        self.assertTrue(self.db.is_dir())

    def test_entrypoint_from_checkout_with_spaces(self):
        checkout = self.db.parent / "fresh checkout"
        for pattern in (
            "dry_run.py", "tradebot_mvp/*.py", "tests/*.py",
            "config/mvp-offline-demo.toml", "tests/fixtures/mvp_signals.jsonl",
        ):
            for source in ROOT.glob(pattern):
                target = checkout / source.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        (checkout / "data").mkdir()
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}

        def run(*args, keys=""):
            result = subprocess.run(
                [sys.executable, "-X", "utf8", *args], cwd=checkout, env=env,
                input=keys, capture_output=True, encoding="utf-8", timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            print("PASS python -X utf8", *args)
            return result.stdout

        run("-m", "compileall", "-q", "tradebot_mvp", "tests", "dry_run.py")
        run("-m", "tradebot_mvp", "replay",
            "--input", "tests/fixtures/mvp_signals.jsonl",
            "--config", "config/mvp-offline-demo.toml",
            "--db", "data/dry_run.sqlite3")
        menu = run("dry_run.py", keys="1\n2\n0\n")
        self.assertEqual(menu.count("Уже обработан"), 2)
        self.assertIn("BTCUSDT LONG LIMIT", menu)
        self.assertIn("BTCUSDT SHORT LIMIT", menu)
        demo = run("dry_run.py", "demo")
        self.assertEqual(demo.count("Уже обработан"), 2)
        history = run("dry_run.py", "history")
        self.assertIn("Событий 3 · Планов 2", history)
        self.assertIn("MISSING_STOP", history)
        self.assertEqual(history.count("BTCUSDT LONG LIMIT"), 1)
        self.assertEqual(history.count("BTCUSDT SHORT LIMIT"), 1)
