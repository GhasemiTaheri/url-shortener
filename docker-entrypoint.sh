#!/bin/sh

set -e

MAX_DB_RETRIES="${MAX_DB_RETRIES:-30}"
DB_RETRY_INTERVAL="${DB_RETRY_INTERVAL:-2}"
db_retry=1

echo "Waiting for PostgreSQL to become ready..."
until python -c 'import os; from sqlalchemy import create_engine; engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True); connection = engine.connect(); connection.close(); engine.dispose()' 2>/dev/null; do
    if [ "$db_retry" -ge "$MAX_DB_RETRIES" ]; then
        echo "ERROR: PostgreSQL was unavailable after ${MAX_DB_RETRIES} attempts; startup aborted." >&2
        exit 1
    fi
    echo "PostgreSQL is not ready (attempt ${db_retry}/${MAX_DB_RETRIES}); retrying in ${DB_RETRY_INTERVAL}s..."
    db_retry=$((db_retry + 1))
    sleep "$DB_RETRY_INTERVAL"
done

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
