# Production API load test

This suite uses [Grafana k6](https://grafana.com/docs/k6/latest/) and measures the three API paths independently:

- `POST /shorten`
- `GET /stats/{short_code}`
- `GET /{short_code}`

The test creates a seed short URL during setup, then runs constant-arrival-rate scenarios. k6 reports request rate and latency, including p95 latency per endpoint through the endpoint tags.

## Run

Run against a production-like environment from a separate load-generator host:

```bash
k6 run \
  -e BASE_URL=https://api.example.com \
  -e TEST_DURATION=5m \
  -e SHORTEN_RPS=25 \
  -e STATS_RPS=250 \
  -e REDIRECT_RPS=250 \
  -e PREALLOCATED_VUS=100 \
  -e MAX_VUS=500 \
  loadtest/k6.js
```

The run fails if any endpoint exceeds 1% errors or its configured p95 threshold. The summary includes `http_reqs` for achieved RPS and tagged `http_req_duration` values for endpoint-specific p95 latency.

Each run also writes an HTML report to `loadtest/resule.html`.

For Grafana Cloud k6, use the same script with `k6 cloud loadtest/k6.js` or configure the project’s normal cloud output. For self-hosted Grafana dashboards, export k6 metrics to the project’s chosen time-series backend and import a k6 dashboard.

## Recommended production procedure

Use a staging environment or a pre-approved production window. Start with low rates, increase in steps, and stop if error rates, p95/p99 latency, PostgreSQL CPU, connection utilization, or pool wait time rises sharply. Ensure the generated `https://loadtest.invalid/...` URLs cannot trigger external network requests; the API only stores them.

The seed URL is `${SEED_URL}/k6-seed` by default and can be overridden with `SEED_URL`.
