# Scalability and Future Improvement Plan

## Executive summary

The current service is a sound single-instance baseline: it uses PostgreSQL as the source of truth, applies database migrations with Alembic, protects uniqueness with database constraints, and updates visit counters atomically. Aggregate counters are stored in a dedicated `short_url_counters` table so redirect lookups do not update rows in `short_urls`. Redirect records use a 30-minute sliding Redis TTL, statistics use a short TTL cache, and redirect analytics use a Redis Stream with a separate worker. The service is suitable for the current scope and provides a clear path to scale.

The V1 load test identified the first capacity boundary. With one API container limited to 1 CPU and 1 GiB RAM, and with a SQLAlchemy pool of 10 connections plus 10 overflow connections, the service handled 100 RPS successfully. At 200 RPS it became saturated, achieved 154.86 RPS, and returned 87.89% errors because of connection-pool timeouts. The 400 RPS run could not provide a valid measurement because its setup request timed out.

The first redirect-path improvements are now applied: redirect reads are cached, analytics are published to a Redis Stream, and a separate worker batches the PostgreSQL writes. The next step is to measure the worker backlog and cache behavior under sustained load, then scale the API horizontally without exceeding the PostgreSQL connection budget.

## 1. Multi-instance deployment

### Recommended operating model

I would deploy the API as stateless instances behind a load balancer. All durable state would remain outside the application process:

```text
Clients
   |
Load balancer
   |
Multiple FastAPI instances
   |----------------------|
Redis / edge cache     PostgreSQL
                            ^
Visit queue -> analytics workers
```

PostgreSQL would remain the authoritative store for short URLs, visit records, and aggregate counters. No URL state, counter, or session data should be held only in an individual API process.

### Changes required for a production multi-instance deployment

1. Run multiple stateless API instances behind a load balancer with readiness and liveness checks.
2. Run `alembic upgrade head` once as a controlled deployment step before routing traffic to the new release.
3. Keep `DATABASE_URL`, `PUBLIC_BASE_URL`, pool settings, proxy settings, and credentials in environment or secret management rather than source code.
4. Configure a trusted proxy chain so recorded client IP addresses are accurate and cannot be spoofed through untrusted headers.
5. Centralize logs, metrics, and traces so an incident can be diagnosed across all instances.
6. Define graceful shutdown and request timeouts so deployments do not terminate requests or leak database connections.

### Dependencies that should be externalized

| Concern | Current implementation | Recommended future design |
|---|---|---|
| URL and visit data | PostgreSQL | Shared managed PostgreSQL with backups, monitoring, and an agreed connection budget |
| Redirect analytics | Redis Stream and separate worker | Managed Redis or another durable queue with retries and dead-letter handling |
| Analytics processing | API process | Separate worker service that batches visit writes and counter updates |
| Redirect lookup | Redis cache with PostgreSQL fallback | Add edge/CDN caching for globally popular links |
| Configuration and secrets | Environment-based configuration | Managed secret and configuration service in deployed environments |
| Observability | Container/application output | Centralized logs, metrics, dashboards, and alerting |

Redis and the queue would improve performance and resilience, but PostgreSQL would remain the durable source of truth. They should not become the only place where URL data is stored.

### Connection-pool sizing and risks

The current maximum of 20 connections is per process, not per deployment. The total possible connection demand is approximately:

```text
API instances × workers per instance × (pool_size + max_overflow)
```

For example, two workers using the current settings could request up to 40 connections in one container. I would therefore agree on a PostgreSQL connection budget before increasing the number of workers or instances, and reserve capacity for migrations, administration, and analytics workers.

The main multi-instance risks and controls are:

- **Connection exhaustion:** use bounded pools, pool timeouts, monitoring, and a deployment-wide connection budget.
- **Hot rows for popular links:** stop incrementing a popular URL's counter synchronously for every redirect; batch analytics updates.
- **Lost analytics work:** monitor Redis persistence, consumer lag, and pending events; use a retry and dead-letter policy.
- **Duplicate visits after retries:** add event IDs or idempotency keys when analytics must not count the same event twice.
- **Cache inconsistency:** short codes are currently immutable, so cache invalidation is simple. Any future edit or delete feature must define invalidation behavior.
- **Migration races:** apply migrations once during deployment, never concurrently from every API instance.
- **Dependency failure:** define backpressure and degraded-mode behavior if Redis, the queue, or analytics workers are unavailable.

## 2. Heavy advertising campaign

For a campaign expected to generate several thousand requests per second, I would use a staged capacity plan rather than increase traffic directly against the current single-instance design.

### Recommended decisions

#### 1. Protect the redirect path — implemented

The redirect response does not wait for a visit insert and counter update. The API publishes a compact visit event to a Redis Stream after preparing the response. Separate workers batch visit inserts and aggregate counter updates, acknowledging events only after the transaction commits.

This is the highest-priority improvement because the current implementation opens a database session and performs two writes for every successful redirect. At high redirect volume, that work consumes application capacity and database connections even though the user only needs a redirect response.

#### 2. Cache popular redirects — implemented with Redis

Cache the stable mapping:

```text
short_code -> original_url
```

Redis currently serves cached redirect lookups without contacting PostgreSQL on a hit. Redirect entries expire after 30 minutes of inactivity and their TTL resets on every hit, limiting memory growth while keeping popular links warm. The current service has no URL edit or delete operation, so redirect cache invalidation is straightforward. Statistics use a short TTL and are invalidated after committed analytics batches; a small freshness window is therefore explicit and acceptable.

#### 3. Scale horizontally — validated by the V2 ramp test

Add API instances behind a load balancer and scale based on measured CPU, request rate, error rate, p95/p99 latency, pool utilization, and PostgreSQL health. PostgreSQL and the connection budget must be sized for the total number of instances and workers.

#### 4. Improve application concurrency

The current handlers use blocking SQLAlchemy operations. If synchronous workers remain the bottleneck after analytics are removed from the request path, I would evaluate asynchronous FastAPI routes with SQLAlchemy `AsyncSession` and `asyncpg`.

This should follow measurement; asynchronous access will improve resource utilization but will not make an inefficient query faster by itself.

#### 5. Increase compute before increasing the pool blindly

The baseline container saturated below 200 RPS with 1 CPU. I would first remove unnecessary database work, move analytics to workers, increase the container to 2 CPUs, and repeat the benchmark. Increasing the pool alone can increase contention and make PostgreSQL saturation arrive sooner.

#### 6. Add protection and controlled rollout

Before the campaign, I would:

- rate-limit abusive or unexpected clients;
- apply bounded queue capacity and request timeouts;
- shed non-critical analytics work before sacrificing redirect availability;
- pre-warm cache entries for known campaign links;
- ramp traffic in stages from a separate load-generator host;
- define rollback, incident ownership, and campaign stop conditions.

### Observability and campaign stop conditions

The following metrics should be visible in one dashboard before the campaign starts:

- request rate, error rate, and p95/p99 latency by endpoint;
- API CPU, memory, and instance count;
- SQLAlchemy checked-out connections, pool wait time, and timeout count;
- PostgreSQL active connections, CPU, query latency, locks, and saturation;
- cache hit rate and cache latency;
- queue depth, publish failures, consumer lag, retries, and dead-letter count;
- analytics freshness and visit-counter update lag.

I would pause the traffic ramp or enable load shedding if error rates increase, p95/p99 latency approaches the client timeout, pool timeouts appear, PostgreSQL becomes saturated, or queue depth grows without recovery.

## Future improvement roadmap

The remaining work is ordered as follows:

1. Run a sustained 1,000-RPS hold and capture Redis stream lag, worker retries, and database health.
2. Tune the Redis batch size and worker count from measured queue lag and database capacity.
3. Add idempotency keys for analytics events and a dead-letter workflow.
4. Benchmark the sequence-based URL creation path under concurrent submissions.
5. Evaluate edge/CDN caching for globally popular redirect links.
6. Increase the API container to 2 CPUs and repeat the load test.
7. Evaluate asynchronous database access if measurements still show worker saturation.
8. Deploy multiple API instances and validate the total PostgreSQL connection budget.
9. Run a staged campaign simulation at and above the expected peak before production traffic.

This approach preserves PostgreSQL as the reliable system of record while separating user-facing redirect capacity from analytics workload. It also gives the team measurable checkpoints instead of relying on a larger connection pool or a higher instance count alone.
