# One source, multiple dispatch systems
**Azure Service Bus · Topics and subscriptions · Python · Ketankumar Singh**

A single order system feeds a warehouse, a courier and an audit trail. A cancellation must reach all three. A courier outage should leave work on its own subscription without holding up warehouse processing.

```mermaid
flowchart LR
  A[Order source] --> T[Service Bus topic]
  T --> W[Warehouse]
  T --> C[Courier]
  T --> L[Audit]
```

| Event | Warehouse | Courier | Audit |
|---|---|---|---|
| created | Yes | | Yes |
| packed | | Yes | Yes |
| cancelled | Yes | Yes | Yes |

## Try it in one minute
Python 3.10+ is sufficient for the local demo. No cloud account required.

```sh
python routing.py
python -m unittest -v test_routing
```

[Four synthetic events](events.json) include a replay of evt-2. The result is **seven recorded deliveries and two duplicate attempts**. Edit [routes.json](routes.json) to change which events each system handles. The same configuration produces SQL filters for the broker.

## What the code implements
- [Azure adapter](service_bus.py) creates a dedicated topic with a ten-minute duplicate detection window. It creates session-enabled subscriptions, installs the business filters, removes the catch-all rule and verifies rule names before publishing.
- MessageId is the event ID. SessionId is the order ID. Sessions preserve broker enqueue order for each order within a subscription. They cannot repair out-of-order events sent upstream.
- [Local sink](routing.py) commits a unique (destination, event ID) row before settlement. A crash after commit and before completion can cause redelivery. The same payload is safe to replay against the same database.
- Invalid contracts or conflicting identifiers are dead-lettered. A transient sink error abandons the message and stops the session. Redelivery is subject to the five-delivery limit.

## Optional Azure rehearsal
Use a fresh **Standard or Premium** test namespace. Provisioning creates billable resources. Authenticate with Azure CLI or managed identity. Use a setup identity with Service Bus Data Owner and separate runtime identities with Data Sender or Data Receiver as applicable. Keep credentials outside this project.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
export SERVICEBUS_FQDN=YOUR_NAMESPACE.servicebus.windows.net
python service_bus.py provision
python service_bus.py send
python service_bus.py warehouse
python service_bus.py courier
python service_bus.py audit
```

Provision once before accepting traffic. The setup intentionally stops if the lab topic already exists. If interrupted, inspect the partial entities before using a fresh sandbox. Consumers drain the sample order session until idle. Use --order to select another session. Inspect deliveries.sqlite and the subscription dead-letter queues. Remove only your disposable lab resources when finished.

## What is verified
[14 local tests](TEST-RESULTS.txt) cover rule parity, durable replay after restart, contract failures, SDK message construction and mocked administration and settlement. No live broker was used. The SQLite sink simulates downstream processing. A multi-instance rollout needs a shared durable inbox, idempotent downstream APIs, lock renewal for long tasks and monitored dead-letter recovery.

Independent interview exercise using fictional orders. No employer source code or private data.

[Microsoft topic filtering guide](https://learn.microsoft.com/azure/service-bus-messaging/topic-filters) · [Related asynchronous audit project](https://github.com/SinghKetanKumar/azure-apim-logic-apps-async-audit)
