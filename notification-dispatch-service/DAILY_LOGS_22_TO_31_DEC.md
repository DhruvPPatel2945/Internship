# Daily Work Logs - Notification Dispatch Service (Stage 2)
# 22 Dec 2026 to 31 Dec 2026

## 22 Dec 2026
Today's assigned tasks: Understand Stage 2 requirements and plan architecture for Notification Dispatch Service.
Tasks completed today: Requirement analysis, finalised tech stack, designed system architecture and folder structure, created Git repository and project setup.
Work description: Studied the problem of sending Email/SMS/WhatsApp notifications for a coaching institute. Decided queue-backed architecture so API does not wait for provider. Selected Node.js + Express for API, PostgreSQL for data, Redis + BullMQ for job queue. Planned modules: auth, templates, recipients/batches, notifications, worker, dead-letter, status. Created project structure and .env.example, docker-compose for Postgres and Redis.
Learning / key takeaways: Why queue is needed for bulk notifications, difference between synchronous and asynchronous sending, and why separate queue per channel is better.
Tomorrow's plan: Design database schema with migrations and indexes.
Technologies / tools used: Node.js, Express, PostgreSQL, Redis, Docker, Git, VS Code

## 23 Dec 2026
Today's assigned tasks: Design database schema with migrations and indexes.
Tasks completed today: Created Prisma schema for users, api_keys, batches, recipients, templates, notifications, notification_attempts and dead_letter_queue. Added enums, relations, unique constraints and indexes. Ran migration and created seed data.
Work description: Modelled students as recipients linked to batches (JEE/NEET). Templates store channel, subject, body and variables. Notifications store rendered body, status, priority, scheduled time, attempts, idempotency key and provider message id. Added indexes on status+scheduled_at, channel+status, recipient+created_at for fast status and list queries. Seeded admin user, JEE batch, sample students and fee reminder/class schedule/result templates.
Learning / key takeaways: Indexing for query patterns, idempotency key to avoid duplicate notifications, storing rendered message for audit.
Tomorrow's plan: Build authentication, validation, consistent error format and template APIs.
Technologies / tools used: PostgreSQL, Prisma ORM, Prisma Migrate, Docker

## 24 Dec 2026
Today's assigned tasks: Build REST API foundation with authentication, validation and consistent error format.
Tasks completed today: Implemented register/login with JWT, API key authentication, Zod validation middleware, request-id middleware, global error handler, and template CRUD APIs with pagination.
Work description: Passwords hashed with bcrypt. Protected routes accept Bearer token or x-api-key. Every error returns same format with success, error code, message and requestId. Template APIs support create, list with search/channel filter and pagination, get, update and deactivate.
Learning / key takeaways: JWT vs API key use cases, why consistent error format helps frontend/Postman testing, validation at API boundary.
Tomorrow's plan: Build recipients, batches and notification creation APIs.
Technologies / tools used: Express, JWT, bcryptjs, Zod, Helmet, CORS, Morgan

## 25 Dec 2026
Today's assigned tasks: Build recipients/batches APIs and notification APIs with pagination.
Tasks completed today: Completed batch and recipient APIs, single notification API, bulk notification API for a full batch, list/get notification APIs, template variable rendering and missing-variable check.
Work description: Notification creation checks template is active, channel matches template, recipient/destination exists, renders {{name}}, {{amount}} type variables, saves notification as QUEUED and returns 202 Accepted. Bulk API queues up to 1000 students from a batch in one request. Added priority (HIGH/NORMAL/LOW), scheduledAt and idempotency key support.
Learning / key takeaways: 202 Accepted for queued work, template rendering, bulk API reduces HTTP calls at scale.
Tomorrow's plan: Integrate Redis + BullMQ job queue and worker with mock providers.
Technologies / tools used: Express, Prisma, Zod, PostgreSQL

## 26 Dec 2026
Today's assigned tasks: Implement job queue and worker for Email/SMS/WhatsApp sending.
Tasks completed today: Created separate BullMQ queues per channel, enqueue service, worker process, and mock providers for Email/SMS/WhatsApp with real SMTP option for email.
Work description: API only enqueues job with notificationId. Worker fetches notification, marks PROCESSING, calls provider, marks SENT with providerMessageId, and logs every attempt in notification_attempts table. Mock provider simulates success and failure for demo, so project works without paid SMS/WhatsApp accounts.
Learning / key takeaways: Producer-consumer pattern, worker as separate process, attempt logging for debugging.
Tomorrow's plan: Add exponential backoff retries and per-channel rate limiting.
Technologies / tools used: Redis, BullMQ, Node.js worker, Nodemailer

## 27 Dec 2026
Today's assigned tasks: Add retries with exponential backoff and per-channel rate limiting.
Tasks completed today: Configured max 5 attempts with exponential backoff 3s, 6s, 12s, 24s. Added rate limits Email 100/min, SMS 30/min, WhatsApp 50/min using BullMQ limiter, configurable from .env.
Work description: On provider failure, worker logs failed attempt, updates lastError and throws error so BullMQ retries after backoff delay. Separate queues and limiters ensure SMS limit does not block Email/WhatsApp and provider quota is not exceeded.
Learning / key takeaways: Exponential backoff prevents hammering a down provider, rate limiting protects provider account from blocking.
Tomorrow's plan: Implement dead-letter handling and status endpoints.
Technologies / tools used: BullMQ, Redis, dotenv

## 28 Dec 2026
Today's assigned tasks: Implement dead-letter handling and status endpoint.
Tasks completed today: After final retry failure, notification moves to DEAD_LETTER status and dead_letter_queue table. Built dead-letter list, retry with corrected destination, delete APIs. Built notification status endpoint, attempts endpoint, cancel endpoint and queue status endpoint.
Work description: Tested failure case using destination ending 0000. Verified retries in worker logs, DLQ entry creation, then retried DLQ with fixed number and verified SENT status. Queue status API shows waiting/active/completed/failed counts and rate limit per channel.
Learning / key takeaways: Dead-letter queue prevents silent data loss, status endpoint is needed for frontend and support team.
Tomorrow's plan: Complete API documentation with Swagger/OpenAPI and Postman, and testing.
Technologies / tools used: BullMQ, Prisma, Express, Postman

## 29 Dec 2026
Today's assigned tasks: Document every endpoint and test complete flow.
Tasks completed today: Created OpenAPI/Swagger documentation for all endpoints, Postman collection, unit test for template renderer, and end-to-end manual testing of auth, templates, single/bulk notification, retry and DLQ.
Work description: Swagger UI available at /api-docs with Bearer/API-key authorization. Tested validation errors, unauthorized access, pagination, missing template variables, scheduled notification and idempotency duplicate request. Fixed bugs found during testing.
Learning / key takeaways: OpenAPI documentation, testing negative cases, importance of example values in Swagger.
Tomorrow's plan: Docker finalisation, 10x capacity estimate and load test script.
Technologies / tools used: Swagger UI, OpenAPI YAML, Postman, Node test runner

## 30 Dec 2026
Today's assigned tasks: Design for 10x load and prepare one-page capacity estimate.
Tasks completed today: Wrote CAPACITY_ESTIMATE.md, added Dockerfile, finalised docker-compose, added k6 load test script, reviewed indexes and scaling points.
Work description: Calculated expected load 50,000 students, 200,000 notifications/day, and 10x load 2,000,000/day, 167/sec peak and 500/sec burst. Estimated API instances, worker count from provider latency and concurrency, database storage growth, Redis memory, and provider rate limit scaling with multiple sender IDs/numbers.
Learning / key takeaways: Capacity estimation, horizontal scaling of stateless API and workers, database partitioning and archiving at scale.
Tomorrow's plan: Final README, screen recording and submission.
Technologies / tools used: Docker, k6, Markdown, PostgreSQL, Redis

## 31 Dec 2026
Today's assigned tasks: Final polish, documentation and submission of Stage 2.
Tasks completed today: Completed README with run instructions, screen recording script, final testing from clean setup, pushed code to repository and prepared submission links/files.
Work description: Verified full flow: docker compose up, migration, seed, API server, worker, Swagger login, template list, WhatsApp notification, status SENT, bulk notification, failure retry, dead-letter retry and queue status. Prepared repository link, API documentation file/link and screen recording as per submission requirement.
Learning / key takeaways: End-to-end project delivery, documentation and demo preparation, queue-backed system design.
Tomorrow's plan: Stage 2 submitted. Await review/feedback and plan Stage 3 improvements.
Technologies / tools used: Git, GitHub, Swagger, Postman, Docker, VS Code
