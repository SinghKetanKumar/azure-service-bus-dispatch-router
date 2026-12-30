"""Optional Azure adapter. Only provision creates entities, in a new topic."""
import argparse
import json
import os
from datetime import timedelta
from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from azure.servicebus.management import ServiceBusAdministrationClient, SqlRuleFilter
from routing import ROUTES, EVENTS, destinations, connect, deliver, predicate

TOPIC = "dispatch-lab-v1"


def provision(admin):
    # A pre-existing topic raises rather than silently changing live subscriptions.
    admin.create_topic(TOPIC, requires_duplicate_detection=True,
                       duplicate_detection_history_time_window=timedelta(minutes=10))
    for name in ROUTES:
        admin.create_subscription(TOPIC, name, requires_session=True, max_delivery_count=5,
                                  dead_lettering_on_message_expiration=True)
        admin.create_rule(TOPIC, name, "business-route", filter=SqlRuleFilter(predicate(name)))
        admin.delete_rule(TOPIC, name, "$Default")
        if {r.name for r in admin.list_rules(TOPIC, name)} != {"business-route"}:
            raise RuntimeError("Unexpected rules. Do not start publishing.")
    print("Provisioned", TOPIC, list(ROUTES))


def send(client):
    with client.get_topic_sender(topic_name=TOPIC) as sender:
        for event in EVENTS:
            destinations(event)
            sender.send_messages(ServiceBusMessage(
                json.dumps(event), message_id=event["eventId"], session_id=event["orderId"],
                application_properties={"eventKind": event["kind"]}, content_type="application/json"))


def receive(client, target, order):
    db = connect("deliveries.sqlite")
    try:
        with client.get_subscription_receiver(topic_name=TOPIC, subscription_name=target,
                                              session_id=order, max_wait_time=5) as receiver:
            for msg in receiver:
                try:
                    event = json.loads(b"".join(msg.body))
                    destinations(event)
                    if event["eventId"] != msg.message_id or event["orderId"] != msg.session_id:
                        raise ValueError("Body and broker IDs differ")
                    result = deliver(db, target, event)
                except (TypeError, ValueError) as exc:
                    receiver.dead_letter_message(msg, reason="InvalidContract",
                                                 error_description=str(exc)[:160])
                except Exception:
                    receiver.abandon_message(msg)
                    raise  # stop this session on a transient failure
                else:
                    receiver.complete_message(msg)
                    print(target, msg.message_id, result)
    finally:
        db.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("command", choices=["provision", "send", *ROUTES])
    cli.add_argument("--order", default="order-44")
    args = cli.parse_args()
    host = os.environ["SERVICEBUS_FQDN"]
    with DefaultAzureCredential() as credential:
        if args.command == "provision":
            with ServiceBusAdministrationClient(host, credential) as admin:
                provision(admin)
        else:
            with ServiceBusClient(host, credential) as bus:
                if args.command == "send":
                    send(bus)
                else:
                    receive(bus, args.command, args.order)
