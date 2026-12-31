# Screen Recording Script (3-4 minutes)
1. Show folder structure and README. Say stack: Node, Express, PostgreSQL, Prisma, Redis, BullMQ.
2. Terminal 1: docker compose up -d. Terminal 2: npm run dev. Terminal 3: npm run worker.
3. Open http://localhost:4000/api-docs - show Swagger endpoints.
4. Login in Swagger: admin@institute.example / Admin@123, copy token, Authorize.
5. GET /templates - show fee_reminder, class_schedule, result_alert.
6. GET /recipients - copy a student id.
7. POST /notifications (WhatsApp class_schedule) - show 202 QUEUED.
8. GET /notifications/{id}/status after 2 seconds - show SENT, attempts 1.
9. POST /notifications/bulk to batch - show queued count.
10. Demo retry + DLQ: POST notification to destination +919999990000 (or payload forceFail true). Show worker logs retrying with backoff, then GET /dead-letter.
11. POST /dead-letter/{id}/retry with fixed destination - show it sends.
12. GET /status/queues - show per-channel rate limits and counts.
13. Show CAPACITY_ESTIMATE.md for 10x design. End.
