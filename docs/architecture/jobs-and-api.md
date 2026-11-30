# Jobs and API (M1)

## Job runner (`jobs/runner.py`)
- Each pipeline stage is a function `fn(ctx: JobContext)` registered under a *kind*. It runs in a worker thread.
- `ctx.report(done, total, current)` stores progress in the `job` table; `ctx.checkpoint()` must be called
  regularly: it blocks while the job is paused and raises `JobCancelled` when cancelled.
- States: `running → paused ↔ running → done | failed | cancelled`. On startup, jobs left `queued/running/paused`
  become `interrupted`; because every stage is idempotent, the user simply starts the stage again and it continues.

## HTTP endpoints
| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Liveness and version |
| `GET /api/sources`, `POST /api/sources`, `DELETE /api/sources/{id}` | Manage source folders. Adding validates the folder exists and doesn't overlap the target folder. Removing only deletes the DB record |
| `GET /api/jobs` | Registered kinds and the latest 50 jobs |
| `POST /api/jobs` `{kind}` | Start a job (202) |
| `POST /api/jobs/{id}/pause\|resume\|cancel` | Control a running job |
| `GET /api/jobs/stream` | Server-Sent Events with job snapshots (sent when they change) |

## Frontend (`frontend/`)
React + Vite + TypeScript + Mantine. M1 has the app shell (navigation), **Sources** page (add/remove folders, empty
state, server errors shown) and **Jobs** page (live progress through SSE). In development, Vite proxies `/api` to
`127.0.0.1:8765`; if `frontend/dist` exists the backend serves it.
