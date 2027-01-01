# Event-Driven Order Pipeline — Agriculture (FPO) (Stage 3)

Event-driven order processing pipeline for a Farmer-Producer Organisation (FPO), moving away from a blocking synchronous order flow to an asynchronous event-driven architecture.

## Problem Statement

In the existing synchronous order flow:
- Buyers wait for payment, stock deduction, and invoice generation inside a single HTTP request.
- A crash after payment leaves orders inconsistent and requires manual reconciliation.
- Slow downstream steps block other orders during peak harvest season.

## Planned Event Flow

```text
order.created  →  order.paid  →  order.fulfilled
```

Independent workers will process each stage asynchronously:
- **Payment worker** — consumes `order.created`, processes payment, emits `order.paid`
- **Fulfilment worker** — consumes `order.paid`, deducts stock FIFO from farmer harvest lots, emits `order.fulfilled`
- **Invoice worker** — consumes `order.fulfilled`, generates invoice and records notification audit log

## Folder Structure

```text
event-driven-order-pipeline-agriculture/
├── events/          # Event JSON Schemas (planned)
├── postman/         # Postman collection (planned)
├── prisma/          # Database schema, migrations & seed (planned)
├── scripts/         # Benchmark & k6 load test scripts (planned)
├── src/
│   ├── config/      # Environment, Prisma & Redis config
│   ├── docs/        # OpenAPI/Swagger docs
│   ├── events/      # Event factory & schema validation
│   ├── middleware/  # Auth, validation, request-id & error handling
│   ├── routes/      # Express API routes
│   ├── services/    # Order & queue services
│   ├── utils/       # Shared helpers & retention logic
│   └── workers/     # Outbox publisher, payment, fulfilment & invoice workers
└── tests/           # Automated tests (planned)
```
