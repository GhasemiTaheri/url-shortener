# Functional Requirements

- The service accepts a long URL through `POST /shorten` and returns a short code and usable short URL.
- The service rejects malformed URLs at the API boundary.
- Every short code is unique and short-code generation handles collisions.
- Submitting the same long URL again returns its existing short code.
- `GET /{short_code}` redirects to the stored original URL.
- `GET /stats/{short_code}` returns the number of visits for that short code.
- An unknown short code returns a clear not-found response from both lookup endpoints.
- A successful redirect records the visitor IP address and visit timestamp.
- URL data persists in a relational database with `original_url`, `short_code`, `created_at`, and visit information.
- Alembic migrations create and evolve the database schema.
- The project includes runnable application code, dependency declarations, documentation, and tests for core behavior.
