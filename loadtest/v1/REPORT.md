# API Load Test — V1

## Executive summary

This benchmark tested the API after applying the following production-like limits to the API container:

- CPU: `1.0` core
- Memory: `1 GiB`
- SQLAlchemy pool size: `10`
- SQLAlchemy max overflow: `10`
- Maximum possible database connections per API instance: `20`
- PostgreSQL `max_connections`: `100`

The instance handled 100 RPS successfully. At 200 RPS, the application became saturated and produced connection-pool timeouts. The 400 RPS run did not reach the load scenarios because the setup request timed out while the application was still saturated; therefore, it is not a valid 400 RPS capacity measurement.

## Test command

The tests used the Grafana k6 script at `../k6.js` with a two-minute duration and this traffic mix:

| Total target | `/shorten` | `/stats` | Redirect |
|---:|---:|---:|---:|
| 100 RPS | 9 | 45 | 46 |
| 200 RPS | 18 | 91 | 91 |
| 400 RPS | 36 | 182 | 182 |

Each run used `PREALLOCATED_VUS=100` and `MAX_VUS=500`.

## Results

| Target RPS | Achieved RPS | Error rate | Result |
|---:|---:|---:|---|
| 100 | 99.98 | 0% | Passed |
| 200 | 154.86 | 87.89% | Failed due to pool exhaustion |
| 400 | Not measured | Setup timed out | Invalid run |

### Endpoint latency

For the successful 100 RPS run:

| Endpoint | p95 latency |
|---|---:|
| Redirect | 8.56 ms |
| `/stats` | 11.09 ms |
| `/shorten` | 17.93 ms |

For the 200 RPS run, the endpoint p95 values reached approximately 60 seconds because requests were waiting for resources and timing out. They should not be interpreted as normal endpoint latency.

## Database and application observations

PostgreSQL was not at its global connection limit:

| Run | PostgreSQL max connections | Connections after run | Active after run |
|---|---:|---:|---:|
| 100 RPS | 100 | 14 | 1 |
| 200 RPS | 100 | 26 | 1 |
| 400 RPS | 100 | 26 | 1 |

The 200 RPS application logs contain SQLAlchemy pool errors:

```text
QueuePool limit of size 10 overflow 10 reached,
connection timed out
```

This means the immediate bottleneck was the API instance’s 20-connection pool and its 1 CPU limit, not PostgreSQL’s `max_connections` setting. The post-run PostgreSQL counts are snapshots after load has drained and do not represent peak usage during the test.

## Important limitations

- The 400 RPS setup request timed out after 60 seconds, so no valid 400 RPS scenario data was collected.
- Application logs were collected after each run and may include earlier container log entries. Pool errors are still clearly present in the 200 and 400 RPS artifacts.
- These results describe one API instance constrained to 1 CPU and 1 GiB RAM. They are not a horizontal-scaling benchmark.

## Conclusion and next steps

The tested instance’s safe demonstrated capacity is 100 RPS. The failure boundary is between 100 and 200 RPS under the current resource and pool limits.

## Artifact index

- `k6-new-100.txt`: raw k6 output for the 100 RPS run.
- `k6-new-200.txt`: raw k6 output for the 200 RPS run.
- `k6-new-400.txt`: raw k6 output for the invalid 400 RPS run.
- `logs-new-100.txt`: API container logs collected after the 100 RPS run.
- `logs-new-200.txt`: API container logs collected after the 200 RPS run.
- `logs-new-400.txt`: API container logs collected after the 400 RPS run.
- `postgres-new-100.txt`, `postgres-new-200.txt`, `postgres-new-400.txt`: PostgreSQL connection snapshots in the order `max_connections`, `total_connections`, `active_connections`.
