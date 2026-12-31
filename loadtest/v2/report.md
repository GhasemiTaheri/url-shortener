# Mixed high-load test report

## Executive finding

The current three-replica deployment handled a mixed workload ramp from 0 to 1,000 RPS over two minutes without application-level failures or meaningful latency degradation. k6 completed 59,979 workload iterations plus the setup request, with a 0.00% HTTP failure rate and 100% endpoint checks passing.

This demonstrates that the deployment can absorb a short 1,000-RPS peak. It does not yet establish a sustained 1,000-RPS capacity limit because the peak was reached only at the end of the ramp and was not held.

## Test profile

- Script: `k6.js`
- Target: `http://127.0.0.1:8000` through Nginx
- Topology: 3 healthy API replicas, one worker per replica; one Redis and one PostgreSQL instance
- Duration: 2 minutes
- Ramp: 0 to 1,000 RPS
- Peak endpoint split: 90 RPS `POST /shorten`, 455 RPS `GET /stats/{short_code}`, 455 RPS `GET /{short_code}`
- k6 allocation: 1,000 pre-allocated VUs and 3,000 maximum VUs per scenario

## k6 result

The linear ramp produced the expected average of approximately 500 RPS. The measured average was 499.78 HTTP requests/second. At the end of the run k6 was generating approximately 999.84 RPS: 89.98 shorten, 454.93 stats, and 454.93 redirect iterations per second.

| Endpoint | Requests | Checks passed | Average | p95 | Max |
|---|---:|---:|---:|---:|---:|
| `POST /shorten` | 5,397 | 5,397 | 6.73 ms | 12.15 ms | 159.53 ms |
| `GET /stats/{short_code}` | 27,291 | 27,291 | 4.26 ms | 8.28 ms | 161.85 ms |
| `GET /{short_code}` | 27,291 | 27,291 | 3.05 ms | 5.52 ms | 117.32 ms |

Overall p95 latency was 8.31 ms, with a 3.93 ms average. All `201`, `200`, and `307` response checks passed. There were no k6 HTTP failures.

## Prometheus observations

- Per-replica request rate peaked at approximately 298 RPS, close to the intended 300 RPS per replica at the peak.
- Aggregate Prometheus request-rate samples reached approximately 873 RPS. This is lower than the exact k6 peak because Prometheus uses 15-second scrapes and the 30-second rate window did not align with the final ramp interval; k6 is the authoritative generated-load measurement here.
- Prometheus reported no 4xx/5xx request series during the test window.
- Prometheus p95 HTTP latency peaked at approximately 13.2 ms across the API during the sampled window.
- Aggregate API CPU peaked at approximately 1.88 cores across the three replicas, below the combined 3-core limit.
- Aggregate API working-set memory peaked at approximately 288 MB.
- Database checked-out connections peaked at 4 in the observed application metric, with no pool-timeout symptoms.

## Findings

1. Horizontal scaling is working: traffic was distributed evenly across the three API replicas, and no single replica became a bottleneck.
2. The current workload is not database-pool-bound at 1,000 peak RPS. The observed pool usage remained low, which is consistent with Redis-backed read paths and asynchronous redirect analytics.
3. Redirect and stats paths have substantial latency headroom against the configured 500 ms p95 target. Shorten also remained far below its 1,000 ms target.
4. The maximum latency outliers were isolated rather than a sustained queueing pattern: k6 max values were 117–162 ms while p95 stayed below 13 ms.
5. A ramp test alone is insufficient to identify the failure boundary. The next likely limiting factors are sustained CPU, PostgreSQL/Redis throughput, analytics-stream backlog, or Nginx/load-generator capacity rather than the request latency observed in this run.

## Improvements exercised by this test

- Redirect and statistics reads were served through the Redis-backed cache with PostgreSQL fallback.
- Redirect analytics were published to Redis Streams and persisted asynchronously by the analytics worker in batches.
- URL creation used preallocated PostgreSQL IDs and Base62 codes, avoiding the former post-insert update.
- Request, cache, database-pool, and analytics metrics were exposed to Prometheus for the observations above.

## Recommendations

- Run a 10–15 minute constant 1,000-RPS hold, followed by 1,250, 1,500, and 2,000 RPS stages, stopping when errors exceed 1%, p95 approaches the client timeout, or queue depth grows continuously.
- Monitor Redis stream length and analytics-worker lag during the hold; redirect request success does not prove that downstream analytics are keeping up.
- Keep the three-replica topology for higher rates and scale horizontally before increasing Uvicorn workers within the existing 1-CPU container limit.
- Add alerting for HTTP error percentage, p95 latency, database pool wait/timeouts, Redis health, and analytics backlog.

## Artifacts

- [Raw k6 output](k6.txt)
- [k6 summary JSON](summary.json)
