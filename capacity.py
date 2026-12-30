"""Read-only Service Bus check and deterministic drain-time model. Python 3.10+."""
import argparse
import json
import math
import os


def snapshot(admin, *, queue=None, topic=None, subscription=None):
    if queue and not (topic or subscription):
        entity = admin.get_queue_runtime_properties(queue)
    elif not queue and topic and subscription:
        entity = admin.get_subscription_runtime_properties(topic, subscription)
    else:
        raise ValueError("Choose one queue OR one topic/subscription pair")
    return entity.active_message_count, entity.dead_letter_message_count


def plan(active, dead, incoming, per_worker, workers, target_minutes, ceiling):
    for n in (active, dead, workers, ceiling):
        if type(n) is not int or n < 0:
            raise ValueError("Counts must be available and non-negative integers")
    if any(not math.isfinite(x) or x < 0 for x in (incoming, per_worker, target_minutes)):
        raise ValueError("Invalid rate or recovery target")
    if not per_worker or not target_minutes or not ceiling or workers > ceiling:
        raise ValueError("Check throughput, target and worker ceiling")
    net = per_worker * workers - incoming
    seconds = 0 if not active else (math.ceil(active / net) if net > 0 else None)
    minimum = math.ceil((incoming + active / (60 * target_minutes)) / per_worker)
    flags = []
    if dead:
        flags.append("investigate_dead_letters")
    if minimum > ceiling:
        flags.append("target_exceeds_safe_capacity")
    elif minimum > workers:
        flags.append("review_scale_out")
    return dict(active=active, dead_letters=dead, net_per_second=net,
                drain_seconds=seconds, minimum_workers=minimum, review=flags,
                release="HOLD" if flags else "PASS")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--queue")
    cli.add_argument("--topic")
    cli.add_argument("--subscription")
    cli.add_argument("--active", type=int)
    cli.add_argument("--dead", type=int)
    for name, dtype in [("incoming", float), ("per-worker", float), ("workers", int),
                        ("target-minutes", float), ("ceiling", int)]:
        cli.add_argument("--"+name, type=dtype, required=True)
    a = cli.parse_args()
    try:
        if a.queue or a.topic or a.subscription:
            if a.active is not None or a.dead is not None:
                cli.error("Do not mix live and offline counts")
            from azure.identity import DefaultAzureCredential
            from azure.servicebus.management import ServiceBusAdministrationClient
            with DefaultAzureCredential() as cred, ServiceBusAdministrationClient(
                    os.environ["SERVICEBUS_FQDN"], cred) as admin:
                active, dead = snapshot(admin, queue=a.queue, topic=a.topic, subscription=a.subscription)
        else:
            active, dead = a.active, a.dead
        result = plan(active, dead, a.incoming, a.per_worker, a.workers, a.target_minutes, a.ceiling)
    except Exception as exc:
        print(json.dumps({"release":"UNKNOWN","error":type(exc).__name__}))
        return 2
    print(json.dumps(result, indent=2))
    return int(result["release"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
