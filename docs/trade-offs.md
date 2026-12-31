# Design Trade-offs

## Reusing a code for a repeated URL

The service stores one row per exact URL and returns the existing code on repeat submission. This avoids duplicate records, makes retries safe for callers, and gives one useful aggregate for a destination. The cost is that separate campaigns cannot receive independent statistics for the same URL. A future campaign feature can add an explicit campaign or alias key.

## Exact URL identity

The initial implementation compares the submitted URL string exactly. It avoids surprising changes to user supplied URLs and keeps the unique constraint simple. Semantically equivalent URLs such as different query ordering may still receive different codes. URL canonicalization can be added later with a separately stored canonical key and careful rules for query parameters, fragments, and tracking values.

## Database constraints over application checks

The application checks for an existing row for the common path, but the database remains the authority through unique constraints. If concurrent requests race, the losing transaction rolls back and reads the winning row. This is reliable across multiple instances, at the cost of handling integrity errors and retries.

## Aggregate counter plus visit rows

Each visit is stored for IP and timestamp analysis, while `visit_count` serves the fast statistics endpoint. The counter is updated with `visit_count + 1` in SQL, avoiding lost updates. This duplicates one fact and requires the insert and update to share a transaction, but it avoids an expensive count query on every stats request.

## Background analytics

Middleware attaches visit recording after the redirect response is prepared, keeping the redirect path short. In-process background work can be lost when a worker crashes and can contend for database connections. A durable queue and worker should replace it when analytics durability or traffic volume requires that guarantee.

## PostgreSQL only

The service uses PostgreSQL in every environment. This keeps local, load-test, and deployed behavior aligned and provides the transactional guarantees, unique constraints, connection pooling, and concurrent-write behavior required by the service. `DATABASE_URL` is validated at startup and rejects non-PostgreSQL URLs; Alembic migrations are the supported schema-management path.
