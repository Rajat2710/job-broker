# Job Broker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or follow the
> checkboxes in order) to implement this plan task by task. Stop after each task.

**Goal:** A Job Broker with API, simulator, trace replay and one Angular page.

**Architecture:** A stateless engine keeps everything in the database: it takes the earliest
pending event, moves the clock to it, handles it and runs the scheduler, one transaction per
event. API, replay command and UI all drive the same engine.

**Tech Stack:** Python 3.12, Django, Django REST Framework, pytest + pytest-django,
PostgreSQL (Docker Compose), SQLite fallback, Angular (current CLI).

**Spec:** `docs/design.md`

## Global Constraints

- Simulated clock only; never `sleep` or `now()` in engine code.
- `DATABASE_URL` selects PostgreSQL; unset means SQLite.
- GPUs in {1,2,4,8}; node prices 1.00 / 4.50 / 8.50 per hour; 10 nodes max; 10-minute minimum.
- App and tests run from the repository alone, in under 10 minutes.
- No module-level mutable state in the engine (restart safety).

## Layout

    backend/config/            Django settings, urls
    backend/broker/models.py   Job, Node, Event, SimState
    backend/broker/billing.py  node types and cost maths (pure)
    backend/broker/cloud.py    fake provider (pure)
    backend/broker/policy.py   queue order and node size (pure)
    backend/broker/engine.py   clock, events, scheduler, submit, cancel
    backend/broker/reports.py  cost and wait reports
    backend/broker/trace.py    CSV loading
    backend/broker/api.py      HTTP endpoints
    backend/broker/management/commands/replay.py
    backend/tests/
    frontend/                  Angular app
    data/01a_trace.csv
    docker-compose.yml, README.md

## Review Focus

1. Bad input to the API (gpus=3, minutes <= 0, unknown priority) returns 400, creates nothing.
2. Cancelling a finished job returns 409 and changes nothing.
3. Two submits with the same key, even at once, give one job (unique constraint, catch
   `IntegrityError`; no two-thread test).
4. Negative or huge "advance" values return 400; time never goes backwards.
5. Loading the trace twice does not double the jobs (loading resets first).

---

## Commits

A task is one sitting; a commit is one behaviour. Commit each as soon as its tests pass.

| Task | Commit messages |
|---|---|
| 1 | Set up Django project and database |
| 2 | Add models; Add billing with 10-minute minimum |
| 3 | Add fake cloud with boot time and failures; Add capacity bursts |
| 4 | Submit job once per client key (P8); Run a job on a new node; Share nodes within one team only (D1, P1); Choose node size (P2); Stop idle nodes (D4, P7) |
| 5 | Retry refused launches (P3); Replace nodes that never start (P4); Cancel queued and running jobs; Record failed jobs without retry (P9) |
| 6 | Order queue by priority and team usage (D2); Protect long-waiting jobs (P5); Free idle node at the limit (P6) |
| 7 | Prove replay is the same after a restart |
| 8 | Add job API; Add queue, node and clock API |
| 9 | Report cost per team with idle share (D5) |
| 10 | Load trace and reject bad rows; Add replay with wait percentiles; Compare with first-come, first-served; Add replay results |
| 11 | Add dashboard page; Add submit and cancel on dashboard |
| 12 | Add Docker setup; Add README and analysis |

---

### Task 1: Skeleton and database

**Files:** `backend/config/*`, `backend/requirements.txt`, `backend/pytest.ini`,
`docker-compose.yml`, `.gitignore`, `backend/tests/test_smoke.py`

**Produces:** a Django project that runs on SQLite, or PostgreSQL via `DATABASE_URL`.

- [ ] Write `test_database_is_reachable`: `SELECT 1` returns 1.
- [ ] Create project, app `broker`, settings reading `DATABASE_URL`; compose service `db`.
- [ ] `cd backend && pytest` passes on SQLite and with Postgres running.
- [ ] Commit.

### Task 2: Models and billing

**Files:** `broker/models.py`, `broker/billing.py`, `tests/test_billing.py`

**Produces:**
- `NODE_TYPES = {"gpu-s": (1, Decimal("1.00")), "gpu-m": (4, Decimal("4.50")), "gpu-l": (8, Decimal("8.50"))}`
- `billed_seconds(launched_at, end_at) -> int` (minimum 600)
- `node_cost(node_type: str, seconds: int) -> Decimal`
- `Job`: client_key (null), team, gpus, priority (0 low, 1 normal, 2 high), estimated_minutes,
  actual_minutes, outcome (succeeded|failed|cancelled), status
  (queued|running|succeeded|failed|cancelled), node (null), submitted_at, started_at,
  finished_at. Unique (team, client_key) when client_key is set.
- `Node`: node_type, team, state (starting|ready|terminated), launched_at, ready_at,
  idle_since, terminated_at, never_ready (bool)
- `Event`: at, rank (0 finish/ready, 1 timer, 2 arrival), kind, job (null), node (null), done
- `SimState` (single row): now, seed, policy, idle_minutes=5, max_nodes=10, launch_attempts,
  blocked (added in Task 5 for P3: node type -> retry time and refusal count)

- [ ] Tests: 3 min bills 600 s; 31 min bills 1860 s; `node_cost("gpu-m", 3600) == Decimal("4.50")`.
- [ ] Implement, migrate, tests pass, commit.

### Task 3: Fake cloud

**Files:** `broker/cloud.py`, `tests/test_cloud.py`

**Produces:**
- `class CapacityUnavailable(Exception)`
- `class LaunchPlan(NamedTuple): ready_after_min: int | None` (None = never ready)
- `class FakeCloud: __init__(self, seed: int, boot=(4, 8), never_ready_rate=0.03, burst_rate=0.03)`
  and `launch_node(node_type: str, now: datetime, attempt: int) -> LaunchPlan`,
  `terminate_node(node_id: int) -> None`
- `class ScriptedCloud(outcomes: list[str], boot_min=6)` with the same two methods; outcomes are
  "ok", "no_capacity", "never"; after the list ends, "ok".
- `attempt` is the global counter `SimState.launch_attempts` (starts at 0, goes up on every
  launch, refused ones too). `ScriptedCloud` uses `outcomes[attempt]`.

Randomness comes only from `random.Random(f"{seed}:{...}")`, so no state is held.
Bursts are computed from the seed and the 10-minute window number. No refusals outside bursts.

- [ ] Tests: same seed and arguments give the same result; `never_ready_rate=1` returns None;
  `burst_rate=1` raises; over 2000 attempts with defaults, never-ready share is 2%-4%.
- [ ] Implement, pass, commit.

### Task 4: Engine, the normal path

**Files:** `broker/engine.py`, `broker/policy.py`, `tests/test_engine.py`, `tests/conftest.py`

**Consumes:** Tasks 2, 3.

**Produces:**
- `Engine(cloud)`
- `submit(team, gpus, priority, estimated_minutes, actual_minutes=None, outcome="succeeded", client_key=None, at=None) -> tuple[Job, bool]`
  (bool = created; actual defaults to estimate; `at` in the future makes an arrival event)
- `run_until(t: datetime) -> None`, `advance(minutes: int) -> None`, `run_to_end() -> None`
- `schedule() -> None`
- `policy.node_size(waiting_gpus: int, team_nodes: int) -> str` (rule P2)

Used GPUs on a node = queued-but-placed plus running jobs on it (this reserves seats on a
starting node). Node choice follows P12. Launch for all waiting jobs, up to the limit (P2).
Idle check is at `max(idle_since + idle_minutes, launched_at + 10 min)`.
Order here is arrival order; Task 6 adds priority and fairness.

- [ ] Tests (ScriptedCloud, 6-minute boot, T0):
  - `test_one_job`: vision 1 GPU, 20 min -> starts T0+6, ends T0+26, node stopped T0+31
  - `test_same_team_shares`: speech 2 GPUs at T0 and T0+1 -> one gpu-m, both start T0+6
  - `test_other_team_gets_own_node`: speech and vision -> two nodes
  - `test_reuses_idle_node`: second vision job at T0+28 starts at T0+28
  - `test_ten_minute_minimum`: idle_minutes=1, 1-minute job -> node stopped T0+10
  - `test_duplicate_key`: second submit returns the first job, created=False
  - `test_node_size`: (1,0)->gpu-s, (2,0)->gpu-m, (8,0)->gpu-l, (1,2)->gpu-l
- [ ] Implement with one `transaction.atomic()` per event; pass; commit.

### Task 5: Failures and cancel

**Files:** `broker/engine.py`, `tests/test_failures.py`

**Produces:** `cancel(job_id: int) -> Job`, raising `AlreadyFinished`.
A refused launch blocks that node type until the retry time and does not count toward the
10-node limit (P3).

- [ ] Tests:
  - `test_capacity_backoff`: ["no_capacity","no_capacity"] -> node launched T0+3, job starts T0+9
  - `test_never_ready`: ["never"] -> first node ends T0+15, second starts the job at T0+21
  - `test_cancel_queued`: never starts
  - `test_cancel_running`: status cancelled, GPUs free, old finish event ignored
  - `test_failed_outcome`: ends failed, not retried
- [ ] Implement, pass, commit.

### Task 6: Queue order and protections

**Files:** `broker/policy.py`, `broker/engine.py`, `tests/test_policy.py`, `tests/test_fairness.py`

**Produces:** `policy.next_job(candidates: list[Job], usage: dict[str, int], now, policy: str) -> Job`
- "fair": key (waited <= 30 min, -priority, usage[team], submitted_at, id), smallest first
- "fcfs": key (submitted_at, id)

`usage` is recalculated after each placement.

- [ ] Tests:
  - `test_high_first`, `test_fewer_gpus_first`, `test_starved_job_first`, `test_fcfs_ignores_priority`
  - `test_starved_job_blocks_new_slots` (P5)
  - `test_idle_node_stopped_at_limit` (max_nodes=1: vision idle, speech arrives -> vision node
    stopped, speech node launched at once)
  - `test_teams_never_share`: after a mixed run of 40 jobs, no node has jobs from two teams
- [ ] Implement, pass, commit.

### Task 7: Restart safety

**Files:** `tests/test_restart.py`

- [ ] `test_split_run_equals_single_run`: 20 jobs with FakeCloud(seed=1); run to the end in one
  go and record (job start, finish, node type, launch, stop). Reset; run to T0+30; build a NEW
  Engine and FakeCloud; run to the end; records are identical.
- [ ] Fix any state held outside the database; pass; commit.

### Task 8: HTTP API

**Files:** `broker/api.py`, `config/urls.py`, `tests/test_api.py`

**Produces:** `POST /api/jobs` (201 new, 200 duplicate), `GET /api/jobs/{id}`,
`POST /api/jobs/{id}/cancel`, `GET /api/queue`, `GET /api/nodes`, `GET /api/sim`,
`POST /api/sim/advance {minutes}`, `/api/sim/run`, `/api/sim/reset`, `/api/sim/load-trace`.

- [ ] Tests for Review Focus 1-4: 400 on gpus=3 / minutes=0 / priority="urgent"; 409 cancelling a
  finished job; duplicate key gives 200 and the same id; advance of -1 or over 20000 gives 400.
- [ ] Implement with DRF serializers; lock the SimState row while advancing; pass; commit.

### Task 9: Cost report

**Files:** `broker/reports.py`, `broker/api.py`, `tests/test_costs.py`

**Produces:** `costs(start, end, now) -> list[dict]` with team, gpu_hours, cost, busy_cost,
idle_cost; `GET /api/costs?from=&to=`.

Cost = billed seconds inside the window (the 10-minute top-up counts when the node ends).
Busy and idle are computed inside the window: clip the node's billed interval and the job
intervals to it. The top-up is idle time at the end.
Busy share = used GPU-seconds / (node GPUs x billed seconds). Never-ready nodes go to "overhead".

- [ ] Tests: one 20-minute 1-GPU job (node 31 min) -> gpu_hours 0.3333, cost 0.5167,
  busy 0.3333, idle 0.1833 (4 decimals); window T0 to T0+15.5 min -> cost 0.2583,
  busy 0.1583, idle 0.1000; never-ready 15 min on gpu-s
  -> overhead 0.25.
- [ ] Implement, pass, commit.

### Task 10: Trace replay and comparison

**Files:** `broker/trace.py`, `broker/reports.py`, `management/commands/replay.py`,
`data/01a_trace.csv`, `tests/test_trace.py`

**Produces:** `load_trace(path, engine) -> tuple[int, list[str]]` (loaded, rejected reasons;
always resets the simulation first),
`wait_stats(jobs) -> dict` per team, command `python manage.py replay --policy fair --policy fcfs`
(resets the simulation data for each run).

Percentiles use nearest rank. Wait = started_at - submitted_at.

- [ ] Tests: real file gives 492 loaded and 2 rejected; times are UTC; loading twice gives
  492 jobs (Review Focus 5); percentile of 1..10 at 90 is 9.
- [ ] Implement, run the replay, save output to `docs/replay-results.md`, commit.
- [ ] STOP: go through the numbers together before writing any conclusion.

### Task 11: Angular page

**Files:** `frontend/` (one dashboard component, one `broker.service.ts`, `proxy.conf.json`)

**Consumes:** Tasks 8, 9 endpoints.

- [ ] Service test with `HttpTestingController`: `advance(10)` posts `{minutes: 10}`.
- [ ] Page: clock with Load trace / +10 min / Run to end / Reset; submit form; queue with Cancel;
  nodes with team, state, used GPUs; cost per team with busy and idle. Refresh every 2 seconds.
- [ ] Show API errors on the page. Check by hand in the browser, then commit.

### Task 12: Run-from-clean and README

**Files:** `README.md`, `docker-compose.yml`, Dockerfiles

- [ ] `docker compose up` starts database, backend (runs migrations) and frontend.
- [ ] README: run steps (with and without Docker), API, decisions, assumptions, replay analysis,
  what was cut, next steps, AI tools used and for what, hours worked.
- [ ] Clone into an empty folder, follow the README exactly, fix what fails, commit.
