# Notification Dispatch Service - EdTech (Stage 2: API & Data Layer)

Queue-backed service for an online coaching institute (JEE/NEET/UPSC) that sends Email / SMS / WhatsApp notifications from templates, with retries, exponential backoff, per-channel rate limiting and dead-letter handling.

## Features
- Database schema with Prisma migrations and indexes (users, api_keys, batches, recipients, templates, notifications, notification_attempts, dead_letter_queue)
- REST API with Zod validation, JWT + API-key authentication, pagination, consistent error format `{ success:false, error:{code,message,details}, requestId }`
- Templates with `{{variables}}`, missing-variable check
- Single + bulk (batch) notifications, priority, scheduling, idempotency key
- BullMQ job queue on Redis, separate queue per channel
- Exponential backoff: 3s, 6s, 12s, 24s, max 5 attempts
- Per-channel rate limiting: Email 100/min, SMS 30/min, WhatsApp 50/min (configurable in .env)
- Dead-letter handling + retry endpoint, status endpoint, queue status endpoint
- Swagger/OpenAPI docs + Postman collection
- Mock providers for demo (destination ending 0000 or containing fail always fails, to demo retry/DLQ). Real SMTP email supported via PROVIDER_MODE=real.
- One-page 10x capacity estimate in CAPACITY_ESTIMATE.md

## Tech Stack
Node.js, Express, PostgreSQL, Prisma, Redis, BullMQ, Zod, JWT, Swagger UI, Docker

## How to Run
Prerequisites: Node 18+, Docker Desktop.

```bash
cp env.example .env   # Windows: copy env.example .env
docker compose up -d
npm install
npx prisma migrate dev --name init
npm run seed
npm run dev        # terminal 1 - API on http://localhost:4000
npm run worker     # terminal 2 - queue workers
```

Open Swagger: http://localhost:4000/api-docs
Seed admin: admin@institute.example / Admin@123

## Quick Test (curl)
```bash
# Login
curl -X POST http://localhost:4000/api/v1/auth/login -H "Content-Type: application/json" -d "{\"email\":\"admin@institute.example\",\"password\":\"Admin@123\"}"
# Use token returned, then list templates
curl http://localhost:4000/api/v1/templates -H "Authorization: Bearer <TOKEN>"
# Queue a notification (use templateId + recipientId from seed/list APIs)
curl -X POST http://localhost:4000/api/v1/notifications -H "Authorization: Bearer <TOKEN>" -H "Content-Type: application/json" -d "{\"templateId\":\"<ID>\",\"channel\":\"WHATSAPP\",\"recipientId\":\"<ID>\",\"payload\":{\"subject\":\"Physics\",\"time\":\"7 AM\",\"date\":\"28 Dec\",\"link\":\"https://class.example/1\"}}"
# Check status
curl http://localhost:4000/api/v1/notifications/<NOTIFICATION_ID>/status -H "Authorization: Bearer <TOKEN>"
```

## Main Endpoints
Auth: POST /api/v1/auth/register, /login, /api-keys
Templates: POST/GET /api/v1/templates, GET/PATCH/DELETE /api/v1/templates/:id
Recipients: POST/GET /api/v1/recipients, POST/GET /api/v1/recipients/batches
Notifications: POST /api/v1/notifications, POST /bulk, GET /, GET /:id, GET /:id/status, GET /:id/attempts, POST /:id/cancel
Status: GET /health, GET /api/v1/status/queues
Dead letter: GET /api/v1/dead-letter, POST /:id/retry, DELETE /:id

Full docs: Swagger at /api-docs, src/docs/openapi.yaml, Postman collection in postman/.

## Tests
```bash
npm test
```

## Submission Checklist
- [ ] Push to GitHub, add repository link
- [ ] API documentation: Swagger screenshot/link + openapi.yaml + Postman collection
- [ ] Screen recording using SCREEN_RECORDING_SCRIPT.md
- [ ] CAPACITY_ESTIMATE.md included
