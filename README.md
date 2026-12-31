# URL Shortener

A focused FastAPI implementation of a persistent URL shortener using PostgreSQL, SQLAlchemy, and Alembic migrations.

## Run locally

```bash
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`; interactive documentation is at `/docs`. Set `DATABASE_URL` to a PostgreSQL connection URL and `PUBLIC_BASE_URL` when the service is not hosted at localhost. Database pool settings can be configured with `POOL_SIZE`, `MAX_OVERFLOW`, and `POOL_TIMEOUT`.

## Run with Docker Compose

The Compose setup starts PostgreSQL, waits for its health check, runs Alembic migrations, and then starts the API:

```bash
docker compose up --build
```

Configuration is in `.env`; copy `.env.example` when creating a new environment. The included password is for local development only and must be replaced for any shared or deployed environment. Stop the services with `docker compose down`; add `-v` only when you intentionally want to remove the PostgreSQL data volume.

## API examples

```bash
curl -X POST http://127.0.0.1:8000/shorten \
  -H 'content-type: application/json' \
  -d '{"long_url":"https://example.com/articles/fastapi"}'

curl -i http://127.0.0.1:8000/<short_code>
curl http://127.0.0.1:8000/stats/<short_code>
```

Submitting an identical URL returns the existing short code. Redirect visits are recorded by reusable middleware after the redirect response is prepared, with an atomic aggregate counter and a detailed visit row.

## Development

```bash
uv run pytest
uv run ruff check .
```

Read [the functional requirements](docs/functional-req.md), [the non-functional requirements](docs/non-functional-req.md), [the trade offs](docs/trade-offs.md), and [the scalability plan](docs/SCALABILITY.md) for design decisions and production follow-up steps.
