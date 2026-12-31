# URL Shortener

URL Shortener is a persistent FastAPI service for creating short, shareable URLs, redirecting requests to their original destinations, and reporting visit counts. PostgreSQL is the source of truth; Redis accelerates read-heavy paths and carries redirect analytics to a separate worker.

The service provides:

- `POST /shorten` — create a short URL or return the existing code for the exact same URL.
- `GET /{short_code}` — return a `307` redirect to the original URL.
- `GET /stats/{short_code}` — return the asynchronously maintained visit count.
- `GET /health` — process health check.
- `GET /metrics` — Prometheus metrics for the API.

## Big picture

```text
                         ┌─────────────────────┐
Clients ── HTTP ────────▶│ Nginx / load balancer│
                         └──────────┬──────────┘
                                    │
                         ┌──────────▼──────────┐
                         │ FastAPI API replicas │
                         │ routes + middleware  │
                         └──────┬─────────┬─────┘
                                │         │
                    redirect/stats reads │ visit event
                                │         ▼
                         ┌──────▼─────┐ Redis Stream
                         │ Redis cache│──────┬───────┐
                         └──────┬─────┘      │       │
                                │ fallback   │       │
                         ┌──────▼────────┐   │  ┌────▼────────────┐
                         │ PostgreSQL    │◀──┘  │ analytics worker │
                         │ durable state │      │ batch + retry   │
                         └───────────────┘      └─────────────────┘
```

The API handles URL creation and redirect responses. Redirect visits are published after the response is prepared, so the redirect does not wait for analytics writes. The worker consumes Redis Stream events, inserts detailed visit rows, atomically updates aggregate counters, invalidates the statistics cache, and acknowledges events only after the PostgreSQL transaction commits.

Analytics are intentionally eventually consistent. A successful redirect can be visible before its visit count is updated. If Redis is unavailable, cache reads fall back to PostgreSQL; Redis availability, stream backlog, and worker failures still need operational monitoring.

## Project structure

```text
app/
├── main.py                         # FastAPI application assembly
├── interface/
│   ├── api.py                      # HTTP routes and response mapping
│   └── schemas.py                  # Pydantic request/response models
├── application/
│   ├── service.py                  # URL creation and analytics workflows
│   ├── view.py                     # Redirect/statistics read operations
│   └── middlewares.py              # Request logging and visit publication
├── infrastructure/
│   ├── database.py                 # Async SQLAlchemy engine/session/pool metrics
│   ├── models.py                   # URL, counter, and visit models
│   ├── redis.py                    # Async Redis client
│   ├── cache.py                    # Redirect and statistics cache
│   ├── metrics.py                  # Prometheus metric definitions
│   ├── observability.py            # JSON logs and request correlation
│   └── sentry.py                   # Optional error/tracing integration
└── analytics_worker.py             # Redis Streams consumer and batch writer
alembic/                            # Database migrations
tests/                              # Unit and API tests
observe_stack/                     # Prometheus, Grafana, and exporters
loadtest/                           # k6 scenarios and test reports
docs/                               # Requirements, trade-offs, and scaling plan
```

The code follows a lightweight layered architecture: the interface layer translates HTTP, the application layer owns use cases, and infrastructure owns databases, caches, metrics, and external integrations. Route handlers stay thin and database migrations are managed with Alembic.

## Main design choices and trade-offs

- PostgreSQL remains the durable system of record. This provides unique constraints, transactions, atomic counter updates, and consistent behavior across instances, at the cost of operating a database in every environment.
- An exact URL is unique. Re-submitting the same URL is idempotent and returns the existing code, but separate campaigns cannot have independent statistics without a future campaign/alias concept.
- Short codes are derived from pre-allocated PostgreSQL sequence IDs using Base62. This avoids random-code collision checks and an extra update round trip; sequence gaps after concurrent conflicts are acceptable.
- Visit details and aggregate counters are both stored. The counter makes `/stats` fast, while visit rows preserve detail for future analysis. This duplicates one fact and requires both writes to commit in one transaction.
- Redis is used as a best-effort cache and analytics stream, not as the source of truth. Redirect cache entries use a 30-minute sliding TTL; statistics remain cached until their short TTL expires. This improves read throughput but introduces cache failure modes and an explicit eventual-consistency window for statistics.
- Analytics are asynchronous and batched. This protects redirect latency and reduces database write amplification, but requires monitoring, retries, and eventually idempotency/dead-letter handling for the strongest delivery guarantees.
- The database pool is bounded to 20 connections per process (`POOL_SIZE + MAX_OVERFLOW`). More replicas or workers multiply that number, so scaling must follow a deployment-wide PostgreSQL connection budget.

More detail is available in [docs/trade-offs.md](docs/trade-offs.md).

## Development iteration

The project evolved in two measured iterations:

1. **V1 baseline:** a single API instance handled 100 RPS successfully. At 200 RPS it saturated at 154.86 RPS and returned 87.89% errors, primarily from connection-pool timeouts. The original redirect path also performed analytics database work in the request process.
2. **V2 improvements:** redirect and statistics caching were added; redirect analytics moved to Redis Streams and a separate batching worker; URL creation began using sequence-based codes; aggregate counters moved to a dedicated table; async SQLAlchemy/`asyncpg` access and metrics were added; and a three-replica deployment was exercised.

The V2 ramp test reached 1,000 RPS with 0% HTTP failures and an overall p95 of 8.31 ms. This was a short ramp, not a sustained capacity limit. The next benchmark should hold 1,000 RPS for 10–15 minutes and observe stream lag, worker retries, Redis, PostgreSQL, CPU, and memory.

## Observability stack

Application observability is built into the service:

- JSON logs to stdout with timestamp, level, service, environment, request ID, status, duration, and error context.
- `X-Request-ID` propagation/generation for request correlation.
- Prometheus metrics at `/metrics` for HTTP volume/latency/in-flight requests, cache hits/misses/errors, database pool checkouts and usage, and analytics batches/events/duration.
- A separate worker metrics endpoint on port `8001` (`ANALYTICS_METRICS_PORT`).
- Optional Sentry error reporting and tracing through `SENTRY_DSN`, `SENTRY_ENVIRONMENT`, and `SENTRY_TRACES_SAMPLE_RATE`.
- Local Prometheus and Grafana stack with PostgreSQL, Redis, and cAdvisor exporters. Provisioned dashboards cover the API, PostgreSQL, and analytics worker.

Start the application stack first, then the observability stack:

```bash
cp observe_stack/.env.observability.example observe_stack/.env.observability
# Edit credentials if needed.
docker compose --env-file observe_stack/.env.observability \
  -f observe_stack/docker-compose.observability.yml up -d
```

Grafana is at `http://localhost:3000`; Prometheus is at `http://localhost:9090`. Full local-stack notes are in [observe_stack/OBSERVABILITY_LOCAL.md](observe_stack/OBSERVABILITY_LOCAL.md).

## Run locally

Requirements: Python 3.14+, `uv`, PostgreSQL, and Redis.

For a quick local PostgreSQL/Redis setup, start only those Compose services:

```bash
cp .env.example .env
docker compose up -d db redis
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`, Swagger UI at `/docs`, and metrics at `/metrics`. To process redirect analytics locally, run the worker in another terminal:

```bash
uv run python -m app.analytics_worker
```

Configuration is loaded from `.env`. Important settings include `DATABASE_URL`, `PUBLIC_BASE_URL`, `REDIS_URL`, `POOL_SIZE`, `MAX_OVERFLOW`, cache TTLs, analytics batch settings, and optional Sentry settings. Never use the example development password in a shared or production environment.

## Run with Docker Compose

The complete Compose setup starts PostgreSQL and Redis, waits for health checks, applies migrations once, starts the API behind Nginx, and starts the analytics worker:

```bash
cp .env.example .env
docker compose up --build
```

The default deployment is configured for three API replicas with one Uvicorn worker per replica. Stop it with `docker compose down`; add `-v` only when intentionally removing the PostgreSQL and Redis data volumes.

## API example

```bash
curl -X POST http://127.0.0.1:8000/shorten \
  -H 'content-type: application/json' \
  -d '{"long_url":"https://example.com/articles/fastapi"}'

curl -i http://127.0.0.1:8000/<short_code>
curl http://127.0.0.1:8000/stats/<short_code>
```

## Development commands

```bash
uv run pytest
uv run ruff check .
uv run alembic upgrade head
```

Load tests use k6. See [loadtest/v1/README.md](loadtest/v1/README.md) for the procedure and [loadtest/v2/report.md](loadtest/v2/report.md) for the latest results.

## Scaling steps

The recommended order is:

1. Run a sustained 1,000-RPS hold and measure analytics backlog, cache behavior, and database health.
2. Tune worker batch size/count from observed lag and PostgreSQL capacity; add event idempotency and a dead-letter workflow.
3. Increase API CPU before increasing connection pools blindly, then repeat the benchmark.
4. Scale stateless API replicas behind the load balancer, keeping the total PostgreSQL connection budget explicit.
5. Add rate limiting, bounded queue capacity, request timeouts, cache pre-warming, and staged rollouts for campaigns.
6. Consider CDN/edge caching for globally popular redirects and managed highly available PostgreSQL/Redis for production.

The key capacity risks are PostgreSQL connections, hot analytics counters, Redis/stream failure, worker lag, and cache inconsistency. The detailed roadmap and operating model are in [docs/SCALABILITY.md](docs/SCALABILITY.md).
