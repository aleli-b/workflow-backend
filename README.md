# Workflow Engine — Backend

A pipeline/workflow engine API. Users build pipelines as directed acyclic graphs of nodes (log, delay, HTTP request) connected by edges, run them asynchronously, and watch every step live over WebSockets. Pipelines are versioned automatically, can be diffed and rolled back, and per-pipeline run statistics are served from a Postgres materialized view.

Built with **Flask**, **PostgreSQL**, **Celery + Redis** and **Flask-SocketIO**. The companion frontend (React Flow + zustand) lives in a separate repository.

---

## Features

- **Graph editing API**: pipelines, nodes and edges with per-type config validation. Cycles are rejected when an edge is inserted, using a recursive CTE.
- **Asynchronous execution**: runs are queued to Celery workers, and the API answers `202` immediately. Nodes execute in topological order.
- **Live updates**: execution, node and log events are pushed to subscribed clients through Socket.IO. Polling endpoints remain as a fallback.
- **Resilience**:
  - per-node timeouts
  - retries with exponential backoff, applied only to retryable errors
  - cooperative cancellation
  - stale-run reaping
  - at most one active run per pipeline, enforced by the database
- **Versioning**: every graph change is snapshotted, with bursts of edits merged together. Each run records the exact version it executed. Versions can be diffed node by node and rolled back.
- **Analytics**: success rate, median duration and rolling average over the last 10 runs, held in a materialized view that Celery beat refreshes every minute.
- **Security**:
  - JWT auth (access and refresh tokens)
  - ownership checks on every resource
  - HTTP nodes blocked from private and internal addresses (SSRF protection)
  - response size limits

---

## Architecture

```mermaid
flowchart LR
    Browser -- REST --> Flask
    Browser <-- Socket.IO --> Flask
    Flask -- enqueue job --> Redis[(Redis)]
    Beat[Celery beat] -- every 60s --> Redis
    Redis -- job --> Worker[Celery worker]
    Worker -- events --> Redis
    Redis -- events --> Flask
    Flask <--> PG[(PostgreSQL)]
    Worker <--> PG
```

| Process | Role |
|---|---|
| **Flask** | REST API and Socket.IO server. Validates requests, creates execution rows and enqueues jobs. |
| **Celery worker** | Runs pipelines (thread pool, 8 concurrent). Writes node results and logs, and emits events. |
| **Celery beat** | Scheduler. Enqueues `stats.refresh` every 60 seconds. |
| **Redis** | Celery's job queue, and the Socket.IO message queue that lets the worker push events through Flask to browsers. |
| **PostgreSQL** | Holds everything that lasts: users, pipelines, versions, executions, node results and logs. |

Run lifecycle:

```
POST /pipelines/:id/executions
  -> row inserted as "pending" -> job queued -> 202
worker claims the row ("pending" -> "running", atomic UPDATE)
  -> nodes run in topological order, each with timeout + retries
  -> every step is written to Postgres, then emitted to room "execution:<id>"
  -> final status: success | failed | cancelled
```

---

## Tech stack

| Area | Choice |
|---|---|
| Language | Python 3.14 |
| Web | Flask 3, Flask-JWT-Extended, Flask-Bcrypt |
| Database | PostgreSQL, SQLAlchemy 2, Flask-Migrate (Alembic) |
| Jobs | Celery 5 (Redis broker, thread pool) |
| Real time | Flask-SocketIO (threading mode, simple-websocket), Redis message queue |
| HTTP nodes | requests |

---

## Getting started

### Prerequisites

- Python 3.14
- PostgreSQL 14+
- Redis 7+

On macOS:

```bash
brew install postgresql redis
brew services start postgresql
brew services start redis
```

### Setup

```bash
git clone https://github.com/aleli-b/workflow-backend.git
cd workflow-backend

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # then edit values
createdb backend_db
flask db upgrade
```

### Run (three processes)

```bash
# 1. API + WebSockets
flask run --debug

# 2. Worker (runs pipelines)
celery -A make_celery worker --loglevel=info

# 3. Scheduler (refreshes stats every 60 s)
celery -A make_celery beat --loglevel=info
```

In VS Code or Cursor, `.vscode/tasks.json` starts all three when the folder opens.

> The worker does **not** auto-reload. Restart it after changing code it uses (services, models, tasks).

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | `dev-key` | Flask secret |
| `JWT_SECRET_KEY` | `dev-jwt-key` | JWT signing key. **Set this in production.** |
| `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` / `DB_NAME` | `backend_user` / empty / `localhost` / `5432` / `backend_db` | Postgres connection |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker and Socket.IO message queue |
| `HTTP_ALLOW_PRIVATE_HOSTS` | `0` | Set to `1` to let HTTP nodes call private or local addresses (development only) |

---

## API reference

All endpoints except register, login and refresh require `Authorization: Bearer <access_token>`. Errors are returned as `{"error": "message"}` with the matching status code (400, 401, 404, 409).

### Auth

| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | `{email, username, password}` → `{user, access_token, refresh_token}` |
| POST | `/auth/login` | `{email, password}` → `{user, access_token, refresh_token}` |
| POST | `/auth/refresh` | Refresh token in the header → `{access_token}` |
| GET | `/auth/me` | Current user |

Access tokens expire after 15 minutes, refresh tokens after 30 days.

### Pipelines, nodes, edges

| Method | Path | Description |
|---|---|---|
| GET / POST | `/pipelines` | List or create (`{name}`) |
| GET / POST | `/pipelines/:id/nodes` | List or create (`{type, label, position: {x, y}, config}`) |
| PATCH / DELETE | `/nodes/:id` | Update any of `label`, `type`, `config`, `position`, or delete |
| GET / POST | `/pipelines/:id/edges` | List or create (`{source, target}`) |
| DELETE | `/edges/:id` | Delete |

Edge creation rejects self-loops (400), cycles (400) and duplicates (409).

### Executions

| Method | Path | Description |
|---|---|---|
| POST | `/pipelines/:id/executions` | Start a run → `202`, or `409` if one is already active |
| GET | `/pipelines/:id/executions` | Run history |
| GET | `/executions/:id` | Run with per-attempt `node_executions` |
| GET | `/executions/:id/logs?after=<log_id>` | Logs after a cursor (up to 500 per page) |
| POST | `/executions/:id/cancel` | Cancel a run → `202`, or `409` if already finished |

Execution statuses: `pending → running → success | failed | cancelled`. A cancelled run passes through `cancelling` while the current node stops. Node attempt statuses: `running`, `success`, `failed`, `skipped`, `cancelled`.

### Versions

| Method | Path | Description |
|---|---|---|
| GET | `/pipelines/:id/versions` | Versions, newest first |
| GET | `/pipelines/:id/versions/:n` | One version with its `{nodes, edges}` snapshot |
| GET | `/pipelines/:id/versions/diff?from=a&to=b` | `added` / `removed` / `modified` (with changed fields) for nodes and edges |
| POST | `/pipelines/:id/versions/:n/rollback` | Restore version `n` as a new version (`409` while a run is active) |

### Stats

| Method | Path | Description |
|---|---|---|
| GET | `/stats` | Stats for all of the caller's pipelines |
| GET | `/pipelines/:id/stats` | `total_runs`, `success_rate`, `median_duration_ms`, `rolling_avg_duration_ms`, `last_run_at` |

Stats count only finished runs and can be up to 60 seconds stale.

---

## Node types

| Type | Config | Default timeout | Default retries |
|---|---|---|---|
| `log` | `message` (1–1000 chars) | 5 s | 0 |
| `delay` | `seconds` (0–30) | 35 s | 0 |
| `http` | `url`, `method` (GET/POST/PUT/PATCH/DELETE) | 15 s | 3 |

Every type also accepts:
- `timeout_seconds`: greater than 0 and up to 120.
- `retries`: an integer from 0 to 5.

HTTP nodes:
- don't follow redirects
- cap the response body at 64 KB
- refuse non-public addresses unless `HTTP_ALLOW_PRIVATE_HOSTS=1`

**Retries** use exponential backoff of 1 s, 2 s, 4 s and so on, capped at 10 s. Only these errors are retried: timeouts, connection failures, DNS failures, HTTP 429 and HTTP 5xx. Client errors (4xx), blocked addresses and invalid config fail immediately. Each attempt is stored as its own `node_executions` row with an `attempt` number.

---

## Real-time events (Socket.IO)

Connect with the access token, then subscribe to a run:

```js
const socket = io(API_URL, { auth: { token: accessToken } });
socket.emit("subscribe", { execution_id }, (ack) => console.log(ack.ok));
```

| Event | Payload |
|---|---|
| `execution_started` | `{execution_id, execution}` |
| `execution_updated` | `{execution_id, execution}` (for example, `cancelling`) |
| `node_started` / `node_finished` | `{execution_id, node_execution}` |
| `log` | `{execution_id, log}` |
| `execution_done` | `{execution_id, execution}` |

Events are emitted only after the matching database commit, so a client that reloads the run from REST never sees data the database doesn't have. Payloads are the same shapes the REST endpoints return, which lets clients merge the two sources by id. The connection is refused without a valid access token, and subscribing to someone else's run returns `{ok: false}`.

---

## Design decisions

**One active run per pipeline.** A partial unique index on `executions(pipeline_id)`, covering only rows `WHERE status IN ('pending','running','cancelling')`, makes Postgres reject a second active run even when two requests race. A friendly check runs first, and the index is the guarantee behind it.

**Atomic claim.** The worker starts a run with `UPDATE ... SET status='running' WHERE status='pending'`. A duplicate delivery of the same job, or a run cancelled before it started, claims zero rows and is skipped.

**Cooperative cancellation.** The status column is the cancel flag. Cancelling sets `cancelling`, and the worker polls it every 250 ms during node execution and backoff sleeps. Threads are never killed, so nothing is left half-written.

**Timeouts.** Each handler runs in a helper thread joined with a deadline. Python can't kill threads, so a timed-out handler is abandoned and its logging is muted.

**Stale-run reaper.** Runs left active for more than 15 minutes, for example after a crash, are marked `failed` ("abandoned") when the next run is created.

**Versioning.**
- **Bursts merge into one version.** Edits within 60 seconds are merged into the latest version, so the final state of a burst is what gets saved.
- **Versions a run used are frozen.** A version that any run used is never overwritten, so each run's recorded version is exactly what it executed.
- **Unchanged graphs reuse the latest version.** At run start, a snapshot is saved only if the graph differs from the latest version.
- **Edits are serialized per pipeline.** Mutations lock the pipeline row (`SELECT ... FOR UPDATE`), so version numbers and cycle checks never race.

**History survives deletes.** `node_executions.node_id` and `execution_logs.node_id` have no foreign key to `nodes`. Deleting a node keeps its run history. Rollback re-creates nodes with their original ids, so restored nodes reconnect to their history.

**Rollback is a real restore.** It deletes nodes that aren't in the target snapshot, upserts the snapshot's nodes, replaces the edges and records the result as a new version. History only ever grows.

**Cycle detection in SQL.** A recursive CTE (`UNION`, so diamond-shaped graphs don't blow up) checks whether the new edge's target can already reach its source. Kahn's algorithm still computes the execution order at run time.

**Materialized view for stats.** The aggregation runs once per minute instead of on every dashboard load. A unique index on `pipeline_id` allows `REFRESH ... CONCURRENTLY`, so reads are never blocked.

**Celery thread pool.** On macOS, Celery's default process pool starts each worker as a fresh process, which can't pickle the Flask-bound task class. Pipelines are I/O-bound (HTTP calls, sleeps), so threads fit well anyway.

**Redis instead of Postgres LISTEN/NOTIFY.** Events are emitted after commits, not inside transactions, so NOTIFY's transactional delivery adds nothing. Redis is already required for Celery.

---

## Project structure

```
app/
├── __init__.py         # app factory: extensions, blueprints, Socket.IO, Celery
├── config.py           # settings + Celery config (beat schedule)
├── celery_app.py       # Celery bound to the Flask app context
├── tasks.py            # executions.run, stats.refresh
├── sockets.py          # connect auth + subscribe
├── extensions.py
├── models/             # User, Pipeline, PipelineVersion, Node, Edge, Execution, NodeExecution, ExecutionLog
├── services/
│   ├── executions.py   # engine: claim, plan, timeouts, retries, cancellation, events
│   ├── handlers.py     # node types, validation, SSRF guard
│   ├── versions.py     # snapshots, diff, rollback, pipeline lock
│   ├── stats.py        # materialized view queries + refresh
│   ├── pipelines.py, nodes.py, edges.py, auth.py, errors.py
├── views/              # thin HTTP blueprints over services
└── utils/              # topological sort, auth helpers
migrations/             # Alembic migrations (incl. partial index + materialized view)
make_celery.py          # Celery entry point
```

Business logic lives in `services/`, and the views only parse requests and serialize responses. Services raise typed `ServiceError`s, which a single error handler turns into JSON responses.

---

## Known limitations

- **No automated test suite in the repo yet.** The engine, sockets, Celery, retries, cancellation and versioning were verified with end-to-end scripts against a running stack.
- **Timed-out handlers can't be killed.** Their threads finish in the background. Retry attempts are capped, so the number of abandoned threads stays bounded.
- **Nodes run one after another**, even when branches are independent. Parallel branches are planned.
- **Up to 60 seconds of staleness in stats.**
- **Socket.IO in threading mode** is fine for development and moderate load. For production, run behind a WSGI server that supports WebSockets, or switch to an eventlet or gevent worker.