# Design Document: Event-Driven Order Pipeline for a Farmer-Producer Organisation

Stage 3: System Design and Performance. Due 12 Jan 2027.

## 1. Context and problem
A farmer-producer organisation (FPO) collects produce from member farmers and sells to retailers, traders and processors. In the old synchronous flow, one HTTP request created the order, called payment, checked and deducted stock, generated invoice and notified the buyer. If payment gateway was slow, buyer waited. If server crashed after payment but before fulfilment, staff had to manually reconcile. During harvest season, many buyers order at the same time, so slow steps block fast orders.

Goal: redesign order flow as events, created to paid to fulfilled, handled by independent workers that can retry, recover from crash and scale separately.

Non-goals for this stage: real payment gateway integration, real SMS/WhatsApp provider, mobile app, and multi-warehouse optimisation. Providers are mocked behind worker interfaces so real providers can replace them without changing events.

## 2. Architecture diagram
![Architecture diagram](architecture.png)

```mermaid
flowchart LR
  Buyer[Buyer / FPO Operator] --> API[Order API]
  API -->|one transaction: order + outbox event| PG[(PostgreSQL)]
  PG --> Publisher[Outbox Publisher]
  Publisher --> Redis[(Redis / BullMQ queues)]
  Redis --> Payment[Payment Worker]
  Redis --> Fulfilment[Fulfilment Worker]
  Redis --> Invoice[Invoice and Notification Worker]
  Payment -->|order.paid via outbox| PG
  Fulfilment -->|order.fulfilled via outbox| PG
  Invoice --> PG
  Redis --> DLQ[Dead-letter events]
  Admin[Admin] --> API
```

## 3. Components
- Order API: authentication, validation, master data, order creation, timeline, soft delete and restore. It returns 202 after saving order and outbox event.
- PostgreSQL: source of truth for farmers, buyers, products, harvest lots, orders, payments, fulfilments, invoices, outbox events, processed events, dead letters and audit logs.
- Outbox publisher: polls pending outbox events and publishes to the correct queue. This solves dual-write problem: order and event are saved in same transaction, so event cannot be lost if API crashes after commit.
- Redis/BullMQ: one queue per stage, payment, fulfilment, invoice and notification. Jobs have retry with exponential backoff, lock and stalled-job recovery.
- Payment worker: consumes order.created, calls mock UPI provider, writes payment, marks PAID and emits order.paid through outbox.
- Fulfilment worker: consumes order.paid, deducts stock FIFO from farmer harvest lots, creates fulfilment, marks FULFILLED and emits order.fulfilled.
- Invoice/notification worker: consumes order.fulfilled and creates invoice and audit/notification log. It also logs payment-failed, fulfilment-failed and cancelled events.
- Dead-letter handling: poison messages and exhausted retries are stored in dead_letter_events with payload and reason. Admin can replay, optionally with corrected event.

## 4. Event schema
Full schema is in EVENT_SCHEMA.md and JSON Schema files in events folder. Every event has eventId, eventType, eventVersion, occurredAt, aggregateType, aggregateId, correlationId, producer and payload.

Events: order.created, order.paid, order.fulfilled, order.payment.failed, order.fulfilment.failed, order.cancelled. All are version 1. Consumers ignore unknown fields. Breaking payload change needs version 2 and both consumers during migration.

## 5. Order state machine
CREATED to PAID to FULFILLED is the happy path. CREATED can go to CANCELLED before payment. Payment failure after retries goes to dead letter for operator action. Insufficient stock goes to FULFILMENT_FAILED and emits order.fulfilment.failed. Workers check current status before acting, so duplicate or late events cannot move order backwards.

## 6. Reliability: retry, poison message, crash recovery
Retry: BullMQ attempts 5, exponential backoff starting 2 seconds. Temporary gateway or database failure is retried.
Poison message: schema-invalid event will never succeed on retry, so worker validates first, moves it to DLQ immediately and acknowledges it. Good orders behind it continue.
Crash recovery: if fulfilment worker is killed during picking delay, its job lock expires, BullMQ stalled checker returns job to queue, restarted worker completes it. Demo steps are in DEMO_WORKER_CRASH.md.
Idempotency: processed_events unique consumer and eventId. Payment, fulfilment and invoice unique orderId. Stock deduction re-checks order status inside transaction. Result is at-least-once delivery with effectively-once business effect. Exactly-once delivery is not claimed.

## 7. Data retention: 7 years, soft deletes only
Farmers, buyers, products, harvest lots and orders have deleted_at, deleted_by, delete_reason and retention_until. DELETE endpoints only soft delete. Normal list queries filter deleted_at is null. Admin can list includeDeleted=true and restore with POST restore endpoint. Every soft delete and restore writes audit log.
Retention_until is created date plus 7 years. No purge job deletes before that date. After 7 years, purge or archive to cold storage requires legal-hold check and admin approval. Orders, payments, invoices and events should be archived by year partition before purge so audit history remains available.
Restore path is tested for farmer, buyer, product and order.

## 8. Performance design
- API does one transaction and returns 202, so buyer latency does not include provider time.
- Indexes: orders status and created_at, buyer and created_at, outbox status and created_at, aggregate and created_at, harvest lots product and deleted_at and created_at.
- Workers scale independently. If fulfilment is bottleneck, run more fulfilment workers. If payment provider is slow, payment queue grows but order creation stays fast.
- Queue depth, failed jobs, DLQ count and outbox pending count are health signals in status endpoint.
- Money is stored in paise as integer to avoid floating-point errors. Quantity is float because produce is sold in kg and quintal.

## 9. Load test before and after
Full method and numbers are in LOAD_TEST_RESULTS.md. Summary of processing-model benchmark, 200 requests at concurrency 20: synchronous baseline p95 391ms and 52.4 req/s, event-driven response p95 15ms and 1440.4 req/s in the model. Real API will add database and network time, so local target is p95 below 80ms for order creation.
Explanation: latency improves because buyer does not wait for payment, stock and invoice. Total worker work remains, so completed-order throughput is limited by slowest worker and provider. Event design improves responsiveness, isolation and recovery, not magic total capacity. Reproduce with npm run benchmark and k6 scripts.

## 10. Trade-offs considered
| Decision | Options considered | Chosen | Why | Cost |
|---|---|---|---|---|
| Sync vs event-driven | Keep one request flow vs events and workers | Event-driven | Fast response, retry, crash recovery, independent scaling | Eventual consistency, frontend must poll timeline |
| Broker | Kafka vs Redis Streams vs BullMQ on Redis | BullMQ | Simple for FPO scale, built-in retry, backoff, stalled recovery, easy local demo | Not a long-retention event log like Kafka, Redis must be persisted and monitored |
| Outbox vs direct publish | Publish from API after DB save vs transactional outbox | Outbox | No lost event if API crashes between DB and broker | Small publishing delay, publisher component to operate |
| Services | Separate microservices vs modular monolith with independent worker processes | Modular monolith, separate workers | One codebase and database for small team, workers still scale and crash independently | Shared database can become bottleneck at very large scale |
| Database | PostgreSQL vs NoSQL | PostgreSQL | Orders, stock and money need transactions and relations | Horizontal write scaling harder, use partitioning and read replicas later |
| Delivery guarantee | Exactly-once claim vs at-least-once plus idempotency | At-least-once plus idempotency | Honest and achievable with retries and crash recovery | Every consumer must be idempotent |
| Ordering | Global ordering vs per-order state machine | Per-order state machine | Global ordering kills parallelism and is not needed across different orders | Worker must guard status transitions |
| Deletes | Hard delete vs soft delete | Soft delete with restore | 7-year retention, audit, accidental delete recovery | Queries must filter deleted rows, storage grows |

When to move to Kafka: if FPO grows to many districts, needs event replay for months, multiple independent analytics consumers, or sustained thousands of events per second. Event envelope and outbox design make that migration possible without changing order API.

## 11. Failure modes
- Payment gateway down: payment jobs retry with backoff, orders stay CREATED, API still accepts orders, DLQ after max attempts.
- Fulfilment worker crash: stalled job recovered by restarted or another worker, no double stock deduction.
- Redis down: outbox events stay PENDING in PostgreSQL and publish when Redis returns.
- PostgreSQL down: API returns 503 on health and cannot accept orders. This is correct because accepting orders without durable storage would lose data.
- Poison event: DLQ immediately, queue continues.
- Insufficient stock: fulfilment-failed event, operator can add harvest lot and replay or cancel/refund in future stage.
- Duplicate event: processed_events and unique constraints skip duplicate effect.

## 12. Security and operations
JWT authentication, password hashing, validation, helmet headers and request IDs. Production needs role-based permissions, secrets manager, TLS, Redis persistence and backup, PostgreSQL backup and restore drill, alerts on DLQ and outbox pending age, and dashboard for queue depth.
Runbook: check health, queue status, DLQ list, order timeline, worker logs, then replay corrected DLQ event.

## 13. Future work
Real UPI/payment webhook with signature verification, refund flow, partial fulfilment, delivery tracking, farmer payout event after fulfilment, WebSocket order status, read replica for reports, Kafka migration path, and archive partitions after retention period.
