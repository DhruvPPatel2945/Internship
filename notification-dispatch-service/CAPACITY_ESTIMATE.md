# One-Page Capacity Estimate - Design for 10x Load

## Expected load (today)
- Students: 50,000. Peak day (result / fee deadline): 4 notifications per student = 200,000/day.
- Peak hour carries ~30% = 60,000/hour = 16.7/sec average, burst 3x = 50/sec.
- Channel split: Email 40%, WhatsApp 35%, SMS 25%.

## 10x design load
- Equivalent students: 500,000. Notifications: 2,000,000/day.
- Peak hour: 600,000/hour = 167/sec average, burst 500/sec.
- Per channel at burst: Email 200/sec, WhatsApp 175/sec, SMS 125/sec.

## API layer
- API is stateless (JWT/API key, no session in memory), so add instances behind a load balancer.
- Bulk endpoint accepts 1,000 recipients/request, so 2M notifications need only 2,000 bulk calls/day, not 2M HTTP calls.
- 1 API instance (2 vCPU) handles ~300 simple req/sec; 2 instances cover 10x with headroom. Idempotency key prevents duplicate sends on client retry.

## Queue and workers
- Separate BullMQ queue per channel in Redis, so SMS provider slowness cannot block Email.
- Per-channel rate limits protect provider quotas: Email 100/min, SMS 30/min, WhatsApp 50/min in dev config; raise per provider contract in production (example SES 200/sec, WhatsApp needs multiple numbers above ~80/sec, SMS needs multiple DLT sender IDs above ~50/sec).
- One worker job takes ~250ms provider latency, concurrency 20 => ~80 jobs/sec/worker.
- Needed at 167/sec: 3 workers. At 500/sec burst: 7 workers. Deploy 4 normally, autoscale to 8 on queue depth.
- Exponential backoff 3s, 6s, 12s, 24s, max 5 attempts spreads retry load instead of hammering a down provider. After that, dead-letter table keeps payload for manual retry.

## Database
- Notification row + indexes ~1 KB, attempts ~0.5 KB. At 2M/day: ~3 GB/day, ~90 GB/month.
- Keep 90 days hot (~270 GB), then archive partitions. Partition notifications monthly by created_at at scale.
- Indexes on (status,scheduled_at), (channel,status), (recipient_id,created_at) keep status/list queries fast without full scans.
- Use PgBouncer connection pooling: API + workers open few DB connections even with many instances.

## Redis
- One queued job ~1 KB. Worst queue depth 100,000 jobs = ~100 MB plus overhead. Provision 2 GB Redis with AOF persistence; Redis is queue only, PostgreSQL is source of truth, so a lost job can be re-queued from QUEUED rows.

## Failure and scaling summary
- Provider down: jobs retry with backoff, then DLQ, API still accepts requests.
- Traffic spike: queue absorbs it, workers scale horizontally, rate limiter respects provider limits.
- Cost driver at 10x is provider charges (SMS/WhatsApp per message), not servers: 4-8 small worker instances + 2 API instances + managed Postgres/Redis cover the design load.
