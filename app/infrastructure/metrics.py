"""Prometheus metrics shared by the API, cache, and analytics components."""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "url_shortener_http_requests_total",
    "Total HTTP requests handled by the API.",
    ("method", "route", "status"),
)
HTTP_REQUEST_DURATION = Histogram(
    "url_shortener_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)
HTTP_IN_FLIGHT = Gauge(
    "url_shortener_http_requests_in_flight",
    "HTTP requests currently being handled.",
)
CACHE_OPERATIONS = Counter(
    "url_shortener_cache_operations_total",
    "Cache operations by cache, operation, and result.",
    ("cache", "operation", "result"),
)
DB_POOL_CONNECTIONS = Gauge(
    "url_shortener_db_pool_connections",
    "Current application database pool connections.",
    ("state",),
)
DB_POOL_CHECKOUTS = Counter(
    "url_shortener_db_pool_checkouts_total",
    "Database connection checkout attempts.",
)
ANALYTICS_BATCHES = Counter(
    "url_shortener_analytics_batches_total",
    "Analytics batches processed by the worker.",
    ("result",),
)
ANALYTICS_EVENTS = Counter(
    "url_shortener_analytics_events_total",
    "Analytics events processed by the worker.",
)
ANALYTICS_BATCH_DURATION = Histogram(
    "url_shortener_analytics_batch_duration_seconds",
    "Analytics batch processing duration in seconds.",
)
