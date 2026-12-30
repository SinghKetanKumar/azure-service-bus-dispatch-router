import json
import unittest
from unittest.mock import MagicMock, Mock, patch
from types import SimpleNamespace
from service_bus import ServiceBusAdministrationClient, ServiceBusClient, TOPIC, provision, receive, send
from routing import EVENTS, ROUTES, connect


class AdapterTests(unittest.TestCase):
    def test_provision(self):
        admin = Mock(spec=ServiceBusAdministrationClient)
        admin.list_rules.return_value = [SimpleNamespace(name="business-route")]
        provision(admin)
        admin.create_topic.assert_called_once()
        for name in ROUTES:
            admin.delete_rule.assert_any_call(TOPIC, name, "$Default")
        self.assertEqual(admin.create_rule.call_count, 3)

    def test_unfiltered_subscription_blocks_setup(self):
        admin = Mock(spec=ServiceBusAdministrationClient)
        admin.list_rules.return_value = [SimpleNamespace(name="$Default")]
        with self.assertRaises(RuntimeError):
            provision(admin)

    def test_wire_metadata(self):
        client = MagicMock(spec=ServiceBusClient)
        send(client)
        calls = client.get_topic_sender.return_value.__enter__.return_value.send_messages.call_args_list
        self.assertEqual(len(calls), 4)
        for (args, _), event in zip(calls, EVENTS):
            msg = args[0]
            self.assertEqual(msg.message_id, event["eventId"])
            self.assertEqual(msg.session_id, event["orderId"])
            self.assertEqual(msg.application_properties["eventKind"], event["kind"])

    def simulate(self, event):
        client = MagicMock(spec=ServiceBusClient)
        rx = client.get_subscription_receiver.return_value.__enter__.return_value
        rx.__iter__.return_value = [SimpleNamespace(body=[json.dumps(event).encode()],
                                                   session_id="order-44", message_id="evt-1")]
        db = connect()
        with patch("service_bus.connect", return_value=db):
            receive(client, "warehouse", "order-44")
        return rx

    def test_complete_valid(self):
        rx = self.simulate(EVENTS[0])
        rx.complete_message.assert_called_once()
        rx.dead_letter_message.assert_not_called()

    def test_dead_letter_id_mismatch(self):
        rx = self.simulate(EVENTS[-1])
        rx.dead_letter_message.assert_called_once()
        rx.complete_message.assert_not_called()
