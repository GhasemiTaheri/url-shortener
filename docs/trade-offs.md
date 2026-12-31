# Design Trade-offs

## Reusing a code for a repeated URL

The service stores one row per exact URL and returns the existing code on repeat submission. This avoids duplicate records, makes retries safe for callers, and gives one useful aggregate for a destination. The cost is that separate campaigns cannot receive independent statistics for the same URL. A future campaign feature can add an explicit campaign or alias key.

## Exact URL identity

The initial implementation compares the submitted URL string exactly. It avoids surprising changes to user supplied URLs and keeps the unique constraint simple. Semantically equivalent URLs such as different query ordering may still receive different codes. URL canonicalization can be added later with a separately stored canonical key and careful rules for query parameters, fragments, and tracking values.

## Database constraints over application checks

The application checks for an existing row for the common path, but the database remains the authority through unique constraints. If concurrent requests race, the losing transaction rolls back and reads the winning row. This is reliable across multiple instances, at the cost of handling integrity errors and retries.

## Aggregate counter plus visit rows

Each visit is stored for IP and timestamp analysis, while the `short_url_counters` table serves the fast statistics endpoint. The counter is updated with `visit_count + 1` in SQL, avoiding lost updates. Keeping the counter separate from `short_urls` prevents analytics writes from modifying the table used for redirect lookups. This duplicates one fact and requires the visit insert and counter update to share a transaction, but it avoids an expensive count query on every stats request.

## Redis-backed background analytics

Middleware publishes a compact visit event to a Redis Stream after the redirect response is prepared. A separate analytics worker consumes the stream and writes the visit row and aggregate counter to PostgreSQL in one transaction. This keeps PostgreSQL writes and connection usage out of the redirect request process and allows analytics workers to scale independently.

The trade-off is eventual consistency: the redirect succeeds before its visit count is persisted. Redis becomes an operational dependency, so the deployment must monitor stream depth, worker lag, retries, and Redis availability. Events are acknowledged only after the PostgreSQL transaction commits; retry handling still needs idempotency if an event is processed successfully but the acknowledgement is lost.

## PostgreSQL only

The service uses PostgreSQL in every environment. This keeps local, load-test, and deployed behavior aligned and provides the transactional guarantees, unique constraints, connection pooling, and concurrent-write behavior required by the service. `DATABASE_URL` is validated at startup and rejects non-PostgreSQL URLs; Alembic migrations are the supported schema-management path.
