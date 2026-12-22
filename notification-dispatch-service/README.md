# Notification Dispatch Service - EdTech (Stage 2)

Queue-backed notification service for an online coaching institute (JEE/NEET/UPSC) to send **Email**, **SMS**, and **WhatsApp** notifications from templates with retries, exponential backoff, per-channel rate limiting, and dead-letter handling.

## Architecture Plan

- **API layer:** Node.js + Express (accepts notification requests and enqueues jobs without blocking on external providers)
- **Database:** PostgreSQL with Prisma ORM
- **Job queue:** Redis + BullMQ with separate queues per channel (`EMAIL`, `SMS`, `WHATSAPP`)
- **Planned modules:**
  - `auth` — JWT and API-key authentication
  - `templates` — reusable templates with `{{variables}}`
  - `recipients/batches` — student and batch management
  - `notifications` — single, bulk, priority, scheduling, and idempotency support
  - `worker` — async sending with retries, exponential backoff, and per-channel rate limiting
  - `dead-letter` — failed job tracking and retry handling
  - `status` — notification, attempt, and queue health endpoints

## Planned Folder Structure

```text
notification-dispatch-service/
├── docker-compose.yml   # PostgreSQL 16 + Redis 7 services
├── env.example          # Environment variable template
├── package.json         # Project dependencies and scripts
├── prisma/              # Database schema, migrations, and seed (planned)
├── src/
│   ├── config/          # Env, Prisma, and Redis configuration
│   ├── docs/            # OpenAPI/Swagger specification
│   ├── middleware/      # Auth, validation, request-id, error handling
│   ├── providers/       # Email, SMS, and WhatsApp provider adapters
│   ├── routes/          # Express route handlers
│   ├── services/        # Business logic and queue enqueue services
│   ├── utils/           # Shared helpers
│   └── workers/         # BullMQ background workers
├── postman/             # Postman collection
├── scripts/             # Load test and utility scripts
└── tests/               # Automated tests
```

## Tech Stack

Node.js, Express, PostgreSQL, Prisma, Redis, BullMQ, Zod, JWT, Swagger UI, Docker

## Initial Setup

Prerequisites: Node.js 18+, Docker Desktop.

```bash
cp env.example .env   # Windows: copy env.example .env
docker compose up -d
npm install
```
