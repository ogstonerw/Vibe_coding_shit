"""TB-001 CON-1..3. Local controls for the frozen OfflineSignalService."""

import argparse
import sqlite3
from pathlib import Path

from tradebot_mvp.config import ConfigError, load_config
from tradebot_mvp.contracts import Source
from tradebot_mvp.journal import ConfigFingerprintMismatch, Journal
from tradebot_mvp.parser import EnvelopeError, parse_envelope
from tradebot_mvp.service import OfflineSignalService

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "dry_run.sqlite3"
CONFIG = ROOT / "config" / "mvp-offline-demo.toml"
EXAMPLES = {
    "1": (Source.SCALPING, 101, "12:00", "BTCUSDT LONG\nENTRY 94700.0\nSTOP 92900.0\nRISK 0.5%"),
    "2": (Source.INTRADAY, 201, "12:01", "BTC ШОРТ\nВХОД 95000.0\nСТОП 97000.0\nРИСК 1/3"),
    "3": (Source.SCALPING, 102, "12:02", "BTCUSDT LONG\nENTRY 94700.0"),
}
QUERY = """
SELECT e.timestamp, e.source, e.disposition, e.reason, i.*
FROM events e LEFT JOIN setups s USING (source, channel_key, message_id, revision)
LEFT JOIN intents i ON i.setup_id = s.setup_id
"""


def show(row):
    if row is None:
        raise sqlite3.DatabaseError
    print(f"\n{row['timestamp']} UTC · {row['source']}")
    if row["disposition"] == "rejected":
        hint = {"MISSING_STOP": "Нет стопа", "MAX_ACTIVE_SETUPS_REACHED": "Уже 5 планов"}
        print("Отклонено ·", hint.get(row["reason"], "План не создан"), row["reason"])
        return
    if (row["disposition"], row["stage"], row["simulated"], row["order_type"]) != (
        "accepted", "OFFLINE_SIMULATION", 1, "LIMIT"
    ):
        raise sqlite3.DatabaseError
    print(f"{row['symbol']} {row['side']} LIMIT · Первая часть позиции, без исполнения")
    print(f"Вход {row['entry_text']} USDT · Стоп {row['stop_text']} USDT")
    print(f"Объём {row['quantity_text']} BTC · Номинал {row['notional_text']} USDT")
    print(f"Риск {row['risk_amount_text']} из {row['risk_budget_text']} USDT")


def submit(service, key):
    source, number, time, text = EXAMPLES[key]
    event = parse_envelope({
        "source": source.value, "channel_id": service.config.channel_for(source),
        "message_id": number, "revision": 0, "timestamp": f"2026-07-24T{time}:00Z",
        "text": text,
    })
    result = service.process_event(event)
    if result.disposition == "conflict":
        print("Конфликт данных · EVENT_IDENTITY_CONFLICT · Новый план не создан")
        return False
    if result.disposition == "duplicate":
        print("Уже обработан · Новая запись не создана. Исходное решение")
    show(service.journal.connection.execute(
        QUERY + " WHERE (e.source, e.channel_key, e.message_id, e.revision) = (?, ?, ?, ?)"
        " AND e.payload_hash = ?", (*event.db_identity, event.payload_hash)
    ).fetchone())
    return True


def history(journal):
    print(f"\nИстория · Событий {journal.event_count()} · Планов {journal.counts()[1]}")
    for row in journal.connection.execute(QUERY + " ORDER BY e.rowid DESC"):
        show(row)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs="?", choices=("menu", "demo", "history"), default="menu")
    command = parser.parse_args(argv).command
    print("TB-001 · DRY_RUN · OFFLINE_SIMULATION · Реальные ордера отключены")
    print("Тестовые сигналы · Журнал data/dry_run.sqlite3")
    try:
        config = load_config(CONFIG)
        if DB.parent.is_symlink() or DB.is_symlink():
            raise OSError
        DB.parent.mkdir(mode=0o700, exist_ok=True)
        with Journal(DB, config.fingerprint) as journal:
            service = OfflineSignalService(config, journal)
            if command == "demo":
                for key in ("1", "1", "3"):
                    if not submit(service, key):
                        return 2
            if command != "menu":
                history(journal)
                return 0
            while True:
                print("\n1 LONG · 2 SHORT · 3 Без стопа · 4 История · 0 Выход")
                key = input("Выберите сигнал или повторите его номер > ").strip()
                if key == "0":
                    return 0
                if key == "4":
                    history(journal)
                elif key in EXAMPLES:
                    submit(service, key)
                else:
                    print("Выберите номер от 0 до 4.")
    except (EOFError, KeyboardInterrupt):
        return 0
    except (ConfigError, ConfigFingerprintMismatch, EnvelopeError, OSError, sqlite3.Error):
        print("Остановка. Проверьте конфигурацию, доступ к журналу и целостность SQLite.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
