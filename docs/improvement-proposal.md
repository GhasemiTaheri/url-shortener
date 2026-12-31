# Performance Improvement Proposal

## Current bottleneck

The load tests showed that the main bottleneck is the API instance rather than PostgreSQL's global connection limit:

- 1 CPU
- 1 GB RAM
- 20 SQLAlchemy connections per process
- Synchronous database calls
- A database write for every redirect visit

The instance handled 100 RPS successfully but became saturated below 200 RPS.

## Improvement status

The queue, batch-write, sequence-allocation, and Redis-cache improvements in this document are implemented in the current branch. As measured in [the V2 load-test report](../loadtest/v2/report.md), three API replicas completed a short ramp to 1,000 RPS with no HTTP failures. That result is a ramp result, not a sustained capacity guarantee; the remaining recommendations below are follow-up work.

## Recommended improvements and remaining work

### 1. Move redirect analytics out of the request path — implemented with Redis

The API now publishes each redirect visit to a Redis Stream after preparing the response. A separate analytics worker consumes the stream and inserts the visit plus atomically increments the aggregate counter in PostgreSQL. This removes database writes from the redirect request process.

Redis Streams are used for the current implementation. The worker consumes events in batches, bulk inserts visit rows, applies all counter increments with one `UPDATE ... CASE` statement, and acknowledges events only after the PostgreSQL transaction commits. It can reclaim pending events after a worker failure. Future improvements can add idempotency keys and move Redis to a managed highly available deployment.

This remains the highest-impact improvement for the original design and should be re-benchmarked before the next scaling change.

### 2. Use asynchronous database access

The route handlers currently use blocking SQLAlchemy calls. Synchronous handlers consume thread-pool workers while waiting for PostgreSQL.

Consider:

- `async` FastAPI routes
- SQLAlchemy `AsyncSession`
- `asyncpg`

This improves concurrent request handling and resource usage. It does not make PostgreSQL queries inherently faster, so it should be combined with query and database optimization.

### 3. Remove unnecessary database round trips — implemented

URL creation now allocates the PostgreSQL ID sequence before insertion, computes the Base62 code in Python, and inserts the URL with both `id` and `short_code` already populated. The unnecessary post-insert code update and `refresh()` round trip have been removed.

The schema migration now enforces `short_code NOT NULL`. Sequence gaps caused by concurrent duplicate submissions are expected and are preferable to an additional update round trip.

### 4. Cache read-heavy endpoints — implemented with Redis

`/stats` and redirect lookups are read-heavy and short codes are stable. The API now uses Redis for:

```text
short_code -> original_url
short_code -> visit_count or statistics
```

Redirect records use a 30-minute sliding TTL: entries expire after inactivity and the TTL resets on every cache hit. Statistics use a short TTL and are invalidated after the analytics worker commits a batch. This keeps redirect lookups off PostgreSQL while limiting Redis memory growth and accepting a small, explicit eventual-consistency window for statistics. Redis failures are handled as cache misses so PostgreSQL remains the source of truth.

### 5. Account for workers when sizing pools — implemented as a deployment constraint

The 20-connection limit is per process, not necessarily per container:

```text
instances × workers × (pool_size + max_overflow)
```

For example, two workers with a 20-connection pool can create up to 40 connections in one container. With a 1 CPU container, start with one worker and increase only after measurement.

### 6. Increase CPU before blindly increasing the pool

Increasing the pool alone may increase contention between the API and PostgreSQL. The preferred order is:

1. Move analytics to a queue and worker.
2. Remove unnecessary queries.
3. Consider asynchronous database access.
4. Increase the container to 2 CPUs.
5. Benchmark again.
6. Scale horizontally with multiple API instances.

### 7. Add observability

Track these metrics during each load test:

- Request count and p95/p99 latency per endpoint.
- SQLAlchemy checked-out connections.
- Pool wait time and timeout count.
- PostgreSQL active connections.
- PostgreSQL query latency.
- API CPU and memory.
- Background analytics queue depth.

## Suggested target architecture

```text
Load balancer
    ├── API instance
    ├── API instance
    └── API instance
          │
       Redis cache
          │
      PostgreSQL

Redirect visit events -> queue -> analytics worker -> PostgreSQL
```

The most useful immediate improvement is moving redirect visit persistence out of the request process, then repeating the benchmark with 2 CPUs per API instance.
