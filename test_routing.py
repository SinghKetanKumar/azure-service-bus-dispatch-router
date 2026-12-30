import tempfile
import unittest
from pathlib import Path
from routing import EVENTS, ROUTES, connect, deliver, destinations, predicate


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)

    def test_created(self):
        self.assertEqual(destinations(EVENTS[0]), ["warehouse","audit"])

    def test_packed(self):
        self.assertEqual(destinations(EVENTS[1]), ["courier","audit"])

    def test_cancelled(self):
        self.assertEqual(destinations(EVENTS[3]), list(ROUTES))

    def test_duplicates_do_not_suppress_other_destinations(self):
        for event in EVENTS:
            for sub in destinations(event):
                deliver(self.db, sub, event)
        self.assertEqual(self.db.execute("SELECT count(*) FROM deliveries").fetchone()[0], 7)

    def test_replay_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sink.db"
            for result in ("recorded", "duplicate"):
                db = connect(path)
                try:
                    self.assertEqual(deliver(db, "warehouse", EVENTS[0]), result)
                finally:
                    db.close()

    def test_conflicting_payload(self):
        deliver(self.db, "audit", EVENTS[0])
        with self.assertRaises(ValueError):
            deliver(self.db, "audit", dict(EVENTS[0], orderId="other"))

    def test_no_misrouting(self):
        with self.assertRaises(ValueError):
            deliver(self.db, "courier", EVENTS[0])

    def test_bad_contracts(self):
        for bad in [None, {}, dict(EVENTS[0], kind="unknown"), dict(EVENTS[0], orderId=" "),
                    dict(EVENTS[0], kind=[]),dict(EVENTS[0], extra=True)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                destinations(bad)

    def test_rules_match_local_decisions(self):
        # Evaluate this small IN-list SQL subset locally, without an Azure broker.
        for sub in ROUTES:
            for event in EVENTS:
                sql = "SELECT 1 FROM (SELECT ? AS eventKind) WHERE " + predicate(sub)
                match = self.db.execute(sql, (event["kind"],)).fetchone()
                self.assertEqual(bool(match), sub in destinations(event))
