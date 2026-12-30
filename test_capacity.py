import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from capacity import plan, snapshot


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        counts = SimpleNamespace(active_message_count=1200, dead_letter_message_count=1)
        self.client.get_queue_runtime_properties.return_value = counts
        self.client.get_subscription_runtime_properties.return_value = counts

    def test_queue_read(self):
        self.assertEqual(snapshot(self.client, queue="updates"), (1200,1))
        self.client.get_queue_runtime_properties.assert_called_once_with("updates")

    def test_subscription_read(self):
        self.assertEqual(snapshot(self.client, topic="dispatch",subscription="audit"), (1200,1))
        self.client.get_subscription_runtime_properties.assert_called_once_with("dispatch","audit")

    def test_invalid_entity(self):
        with self.assertRaises(ValueError):
            snapshot(self.client, topic="events")

    def test_drain_includes_new_traffic(self):
        r = plan(1200,0,30,20,2,2,5)
        self.assertEqual((r["drain_seconds"],r["minimum_workers"],r["release"]),(120,2,"PASS"))

    def test_saturated(self):
        r = plan(1200,0,40,20,2,2,5)
        self.assertIsNone(r["drain_seconds"])
        self.assertEqual(r["minimum_workers"],3)
        self.assertEqual(r["release"],"HOLD")

    def test_downstream_ceiling(self):
        r = plan(12000,0,40,20,2,2,4)
        self.assertIn("target_exceeds_safe_capacity",r["review"])

    def test_dead_letters_hold_even_if_empty(self):
        self.assertEqual(plan(0,1,0,5,0,2,1)["release"],"HOLD")

    def test_unknown_never_treated_as_zero(self):
        with self.assertRaises(ValueError):
            plan(None,0,0,5,1,2,1)

    def test_invalid_inputs(self):
        for x in (0,-1,float("nan"),float("inf")):
            with self.assertRaises(ValueError):
                plan(1,0,0,x,1,2,3)
