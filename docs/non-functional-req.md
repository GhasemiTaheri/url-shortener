# Non-functional Requirements

- Use FastAPI with clear, typed request and response models and thin route handlers.
- Use SQLAlchemy with connection pooling so requests reuse database connections.
- Use database unique constraints and transaction boundaries to protect concurrent inserts.
- Increment visit counters atomically so concurrent redirects do not lose updates.
- Keep the statistics query lightweight by reading an aggregate counter instead of counting visit rows.
- Implement visit logging through reusable middleware or a decorator rather than duplicating it in routes.
- Keep analytics work from materially delaying the redirect response; the initial implementation may use post-response background work.
- Document consistency, failure, and scaling behavior for multi-instance deployment and several thousand redirects per second.
- Do not place credentials or environment-specific configuration in source code.
- Provide focused tests for validation, repeat submissions, redirects, statistics, collisions, and concurrent updates.
