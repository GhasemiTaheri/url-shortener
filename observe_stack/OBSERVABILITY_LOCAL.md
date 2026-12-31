# Local observability stack

Sentry is not part of this local Compose stack. The application sends errors
and optional traces to a remote Sentry project using `SENTRY_DSN` from the
project root `.env`.

```bash
cp observe_stack/.env.observability.example observe_stack/.env.observability
# Edit observe_stack/.env.observability and set local Grafana credentials.
docker compose --env-file observe_stack/.env.observability \
  -f observe_stack/docker-compose.observability.yml up -d
```

Grafana is available at `http://localhost:3000` with the configured
`GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` values. The `URL Shortener
Overview` dashboard is provisioned automatically from
`grafana/dashboards/url-shortener.json`.

Prometheus is available at `http://localhost:9090`.

The application Compose stack should be running in the same project/network so
Prometheus can scrape `api:8000`, `analytics-worker:8001`, `db`, and `redis`.

Configure the remote Sentry project in the root `.env`:

```dotenv
SENTRY_DSN=https://<public-key>@o<org-id>.ingest.sentry.io/<project-id>
SENTRY_ENVIRONMENT=production
SENTRY_TRACES_SAMPLE_RATE=0.0
```
