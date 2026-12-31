# URL Shortener — Application Configuration and Flow Archive

**Archive:** V1 baseline  
**Snapshot date:** 2026-12-31  
**Purpose:** Preserve the application structure, runtime configuration, request flows, and load-test assumptions before improvements are applied.

## 1. System overview

```mermaid
flowchart LR
    Client[HTTP client / k6] --> API[FastAPI app\napp.main:app]
    API --> MW[VisitLoggingMiddleware]
    MW --> Routes[API router\napp/interface/api.py]
    Routes --> Service[Application services\ncreate_or_get_url / record_visit]
    Routes --> View[Read-only views\nget_short_url]
    Service --> ORM[SQLAlchemy ORM]
    View --> ORM
    ORM --> PG[(PostgreSQL 16)]
    Service -. background task .-> MW
```

The service is a single FastAPI application backed by PostgreSQL. SQLAlchemy owns the connection pool and ORM sessions; Alembic applies the schema migrations during container startup.

## 2. Repository map

| Area | Current responsibility |
|---|---|
| `app/main.py` | Creates the FastAPI app, installs visit middleware, includes the router |
| `app/interface/api.py` | HTTP endpoints, dependency injection, response/error mapping |
| `app/interface/schemas.py` | Pydantic request and response models |
| `app/application/service.py` | URL creation, Base62 code generation, visit persistence and atomic counter update |
| `app/application/view.py` | Read-only URL lookups |
| `app/application/analytics.py` | Adds redirect visit recording as a Starlette background task |
| `app/infrastructure/database.py` | Settings-backed engine, pool, session factory, request sessions |
| `app/infrastructure/models.py` | `short_urls` and `visits` SQLAlchemy models |
| `app/settings.py` | Environment configuration and validation |
| `alembic/versions/` | Database schema history (`0001`, `0002`) |
| `loadtest/k6.js` | Constant-arrival-rate load test for shorten, stats, and redirect |

## 3. HTTP request flows

### Create or resolve a short URL — `POST /shorten`

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Shorten route
    participant S as URL service
    participant DB as PostgreSQL

    C->>R: JSON request with long_url
    R->>R: Validate AnyHttpUrl
    R->>S: original_url
    S->>DB: INSERT short_urls with original_url
    DB-->>S: generated id
    S->>S: make_code from id using Base62
    S->>DB: UPDATE short_code and commit
    DB-->>S: persisted ShortURL
    S-->>R: ShortURL
    R-->>C: 201 response with short_code and short_url

    Note over S,DB: Unique original_url handles concurrent duplicates.
    S->>DB: On conflict, rollback and select existing URL
```

Responses and failures:

- `201 Created`: short code and URL are returned. An identical original URL resolves to the existing row.
- `409 Conflict`: a database conflict cannot be resolved to an existing URL.
- `503 Service Unavailable`: another SQLAlchemy storage error occurs.
- `422 Unprocessable Entity`: `long_url` is not a valid HTTP(S) URL.

### Redirect — `GET /{short_code}`

```mermaid
sequenceDiagram
    participant C as Client
    participant M as VisitLoggingMiddleware
    participant R as Redirect route
    participant DB as PostgreSQL
    participant B as BackgroundTask

    C->>M: GET short code path
    M->>R: call_next(request)
    R->>DB: Select short URL by short code
    alt code exists
        DB-->>R: ShortURL
        R->>R: Store short URL in request state
        R-->>M: 307 with original URL location
        M->>B: Schedule visit recording with id and client IP
        M-->>C: 307 redirect
        B->>DB: INSERT visits
        B->>DB: Atomically increment visit count
        B->>DB: Commit
    else code missing
        DB-->>R: no row
        R-->>C: 404 short code not found
    end
```

Visit recording is attached only when the response is a 3xx response and the route stored a `short_url` on the request. The visit row and aggregate counter are committed in the same transaction. A failed visit task can surface in the server task context, but it does not change the already-prepared redirect response.

### Statistics — `GET /stats/{short_code}`

```mermaid
flowchart LR
    A[GET stats by short code] --> B[Session dependency]
    B --> C[Select short URL by short code]
    C -->|found| D[200 response with short code and visit count]
    C -->|missing| E[404 short code not found]
```

## 4. Data model and migration state

```mermaid
erDiagram
    SHORT_URLS ||--o{ VISITS : receives
    SHORT_URLS {
        integer id PK
        text original_url UK
        varchar short_code UK
        datetime created_at
        integer visit_count
    }
    VISITS {
        integer id PK
        integer short_url_id FK
        varchar ip_address
        datetime visited_at
    }
```

Migration history:

1. `0001_create_url_tables`: creates `short_urls`, `visits`, uniqueness constraints, foreign key, and indexes.
2. `0002_allow_id_derived_short_codes`: makes `short_urls.short_code` nullable so the row can be inserted before the database-generated ID is Base62-encoded into the code.

## 5. Runtime and deployment configuration

### Application settings

Loaded by `pydantic-settings` from environment variables and `.env`:

| Setting | Default / requirement | Current behavior |
|---|---|---|
| `DATABASE_URL` | Required | Must begin with `postgresql://` or `postgresql+...` |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Used to construct `short_url` in `POST /shorten` responses |
| `POOL_SIZE` | `10` | SQLAlchemy steady-state pool size; minimum `1` |
| `MAX_OVERFLOW` | `10` | Temporary connections above pool size; minimum `0` |
| `POOL_TIMEOUT` | `30` seconds | Wait for a pool connection; must be positive |
| pool connection budget | `POOL_SIZE + MAX_OVERFLOW <= 20` | Enforced per API instance at settings validation |

SQLAlchemy engine options:

```text
pool_pre_ping = true
pool_size = POOL_SIZE             # baseline: 10
max_overflow = MAX_OVERFLOW       # baseline: 10
pool_timeout = POOL_TIMEOUT       # baseline: 30s
autoflush = false
expire_on_commit = false
```

### Container topology

```mermaid
flowchart TB
    Compose[Docker Compose]
    Compose --> DB[db\npostgres:16-alpine\nvolume: postgres_data]
    Compose --> API[api\npython:3.14-slim\n1 CPU / 1 GiB]
    DB -->|healthcheck: pg_isready| API
    API --> Wait[Wait for DATABASE_URL\nup to MAX_DB_RETRIES]
    Wait --> Mig[alembic upgrade head]
    Mig --> Uvicorn[uvicorn app.main:app\n0.0.0.0:8000]
    Uvicorn --> DB
```

The Docker entrypoint waits for a connectable PostgreSQL database, runs migrations, and then starts Uvicorn. Compose maps `${APP_PORT}:8000`; database credentials and URLs are supplied through `.env` / Compose environment variables.

## 6. Load-test configuration at this archive point

The test script is `loadtest/k6.js`. It creates one seed URL in `setup()` and shares its short code with the stats and redirect scenarios.

| Variable | Default | Meaning |
|---|---:|---|
| `BASE_URL` | `http://127.0.0.1:8000` | Target API |
| `TEST_DURATION` | `2m` | Duration of each scenario |
| `SHORTEN_RPS` | `10` | Constant arrival rate for `POST /shorten` |
| `STATS_RPS` | `50` | Constant arrival rate for `/stats/{short_code}` |
| `REDIRECT_RPS` | `50` | Constant arrival rate for `GET /{short_code}` |
| `PREALLOCATED_VUS` | `20` | Initial VUs per scenario |
| `MAX_VUS` | `100` | Maximum VUs per scenario |
| `SEED_URL` | `https://example.com` | Base for the setup seed URL |

Each endpoint has a `<1%` failure-rate threshold. p95 thresholds are `1000 ms` for shorten and `500 ms` for stats and redirect. Redirect requests disable k6's automatic following of redirects and expect `307`.

### Archived V1 load-test result

The existing V1 report used `PREALLOCATED_VUS=100`, `MAX_VUS=500`, and the following traffic mix:

| Total target | Shorten | Stats | Redirect | Outcome |
|---:|---:|---:|---:|---|
| 100 RPS | 9 | 45 | 46 | Passed; 99.98 achieved RPS, 0% errors |
| 200 RPS | 18 | 91 | 91 | Failed; 154.86 achieved RPS, 87.89% errors, pool timeouts |
| 400 RPS | 36 | 182 | 182 | Invalid measurement; setup timed out |

The demonstrated safe capacity in the archived report is 100 RPS for one API container constrained to 1 CPU, 1 GiB RAM, and a maximum 20 SQLAlchemy connections. PostgreSQL's global connection limit was 100; the reported bottleneck was the API instance's pool/CPU boundary rather than the PostgreSQL global limit.

## 7. Baseline commands

```bash
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
uv run pytest
uv run ruff check .
docker compose up --build
```

API documentation is available at `/docs`. This file describes the pre-improvement baseline; future changes should add a new versioned archive rather than rewriting this snapshot.
