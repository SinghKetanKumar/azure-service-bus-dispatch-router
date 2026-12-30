# When will the courier catch up?

During a release, warehouse messages are flowing but the courier subscription is growing. The incident lead needs to decide whether to scale, stop the rollout or escalate to the partner.

## Reproduce the decision
Run these offline from the repository root. The second command intentionally exits 1.

```sh
python capacity.py --active 1200 --dead 0 --incoming 30 --per-worker 20 --workers 2 --target-minutes 2 --ceiling 5
python capacity.py --active 1200 --dead 0 --incoming 40 --per-worker 20 --workers 2 --target-minutes 2 --ceiling 5
python -m unittest -v test_capacity
```

| Incoming events/s | Available processing/s | Net drain/s | Drain time | Gate |
|---|---|---|---|---|
| 30 | 40 | 10 | 2 min | PASS at the threshold |
| 40 | 40 | 0 | No finite estimate | HOLD, review a third worker |
| 40 with one blocked session | Varies | Unknown | Measure session age | Investigate before scaling |

The lower bound for workers is the ceiling of (incoming rate + active count / target seconds) divided by measured completions per worker per second. The ceiling input represents the safe downstream concurrency budget. Throughput is an assumption, not a benchmark. Session skew, retries, locks and downstream throttling can make this bound optimistic. Alert separately on the oldest event age and the business SLA. A count alone cannot measure latency.

## Optional live read
Install the root requirements, configure SERVICEBUS_FQDN and an authorised Azure identity with runtime-property read access. This tool never consumes messages, changes scale or replays the DLQ.

```sh
python capacity.py --topic dispatch-lab-v1 --subscription courier --incoming 30 --per-worker 20 --workers 2 --target-minutes 2 --ceiling 5
```

For a queue, replace the topic/subscription pair with --queue NAME. Active and dead-letter counts are separate. Exit 0 means this sample gate passed, 1 means hold for review, 2 means invalid inputs or unknown telemetry. Treat unknown as a blocked release. In production use a time series and an agreed error budget.

## Incident playbook

1. **On-call engineer** compares subscription age, arrival and completion rates, dependency latency, delivery count and dead-letter reason over the same window. Confirm whether the symptom is isolated to one partner.
2. **Integration lead** pauses rollout on a contract regression. If the partner is throttling, cap concurrency and apply backoff. Increasing workers can amplify the outage. If the dependency is healthy, verify independent sessions are available before scaling.
3. **Service owner** checks whether the destination already applied the business change. Fix the contract or dependency, then replay one synthetic or authorised canary with the original business event ID. Check the deduplication window and avoid silent broker suppression. Never purge the DLQ as a recovery step.
4. **Release owner** restores the previous consumer for a code regression, preserves pending messages and resumes only after lag falls, dead letters stop growing and reconciliation succeeds. Record the timeline, observed impact and follow-up owner.

## Hosting decision for a .NET Functions implementation

| Requirement | Starting point | What would change the choice |
|---|---|---|
| Bursty independent sessions with private outbound traffic | Evaluate Flex Consumption with VNet integration | Benchmark startup, regional availability, extension support and subnet capacity |
| Sustained, latency-sensitive processing | Compare Premium prewarmed capacity with Flex always-ready | Measure tail latency and cost per completed operation |
| Existing dedicated capacity | Evaluate an App Service plan with Always On | Confirm isolation, scale policy and headroom before sharing |

Outbound VNet integration and an inbound private endpoint solve different problems. Validate private DNS, route tables and access to host storage, Service Bus and monitoring from the running app. Use a .NET isolated worker for a new C# port. The executable adapter in this project is Python.

[Functions networking](https://learn.microsoft.com/azure/azure-functions/functions-networking-options) · [Operations tests](OPERATIONS-TESTS.txt)
