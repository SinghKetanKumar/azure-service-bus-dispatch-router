"""Shared contract, routing rules and durable demonstration sink."""
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).parent
ROUTES = json.loads((ROOT / "routes.json").read_text())
KINDS = {"created", "packed", "cancelled"}
EVENTS = json.loads((ROOT / "events.json").read_text())


def destinations(event):
    if not isinstance(event, dict) or set(event) != {"eventId", "orderId", "kind"}:
        raise ValueError("Invalid event fields")
    for key in ("eventId", "orderId"):
        if not isinstance(event[key], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", event[key]):
            raise ValueError("Invalid identifier")
    if not isinstance(event["kind"], str) or event["kind"] not in KINDS:
        raise ValueError("Unknown kind")
    return [name for name, kinds in ROUTES.items() if event["kind"] in kinds]


def predicate(target):
    kinds = ROUTES[target]
    if not kinds or not set(kinds) <= KINDS:
        raise ValueError("Invalid route configuration")
    return "eventKind IN (" + ", ".join("'" + k + "'" for k in kinds) + ")"


def connect(filename=":memory:"):
    db = sqlite3.connect(filename, timeout=5)
    db.execute("""CREATE TABLE IF NOT EXISTS deliveries(
      target TEXT, event_id TEXT, order_id TEXT, kind TEXT,
      PRIMARY KEY(target, event_id))""")
    return db


def deliver(db, target, event):
    if target not in destinations(event):
        raise ValueError("Wrong subscription")
    row = (target, event["eventId"], event["orderId"], event["kind"])
    with db:
        inserted = db.execute("INSERT OR IGNORE INTO deliveries VALUES(?,?,?,?)", row)
        if inserted.rowcount:
            return "recorded"
        old = db.execute("SELECT order_id,kind FROM deliveries WHERE target=? AND event_id=?",
                         row[:2]).fetchone()
        if old != row[2:]:
            raise ValueError("Event ID already used for different data")
        return "duplicate"


if __name__ == "__main__":
    sink = connect()
    for item in EVENTS:
        for sub in destinations(item):
            print(item["eventId"], item["kind"], sub, deliver(sink, sub, item))
