# Performance Improvement Proposal

## Current bottleneck

The load tests showed that the main bottleneck is the API instance rather than PostgreSQL's global connection limit:

- 1 CPU
- 1 GB RAM
- 20 SQLAlchemy connections per process
- Synchronous database calls
- A database write for every redirect visit

The instance handled 100 RPS successfully but became saturated below 200 RPS.

## Recommended improvements

### 1. Move redirect analytics out of the request path

Every redirect currently creates a background task that opens a database session, inserts a visit, and updates the aggregate counter. At high redirect traffic, this still consumes application threads and database connections.

Use Redis, RabbitMQ, or Kafka to queue visit events. A separate worker can batch visit inserts and counter updates. Aggregate counters can also be updated periodically instead of once per redirect.

This is the highest-impact improvement for the current design.

### 2. Use asynchronous database access

The route handlers currently use blocking SQLAlchemy calls. Synchronous handlers consume thread-pool workers while waiting for PostgreSQL.

Consider:

- `async` FastAPI routes
- SQLAlchemy `AsyncSession`
- `asyncpg`

This improves concurrent request handling and resource usage. It does not make PostgreSQL queries inherently faster, so it should be combined with query and database optimization.

### 3. Remove unnecessary database round trips

URL creation currently performs an insert/flush, assigns the Base62 code, commits, and refreshes the object. The `refresh()` is likely unnecessary because the generated ID and assigned code are already available after the commit.

For a stronger design, use a PostgreSQL sequence to generate the ID before insertion, calculate the Base62 code, and insert both values in one statement. Then `short_code` can remain `NOT NULL` without a temporary nullable state.

### 4. Cache read-heavy endpoints

`/stats` and redirect lookups are read-heavy and short codes are stable. Redis can cache:

```text
short_code -> original_url
short_code -> visit_count or statistics
```

The redirect path could then avoid PostgreSQL for most requests. Cache invalidation is simple while the API has no URL edit or delete operation.

### 5. Account for workers when sizing pools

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
