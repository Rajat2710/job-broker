# Job Broker

Takes GPU jobs from teams, places them on rented machines (nodes), stops idle ones and reports
cost per team. Nothing really runs: a simulated clock and a fake cloud stand in.

Rules and decisions: [docs/design.md](docs/design.md). Tasks: [docs/plan.md](docs/plan.md).

## Run with Docker

    docker compose up

Page: http://localhost:4200. API: http://localhost:8000/api/sim.
After changing code, use `docker compose up --build`.

## Run without Docker

Needs Python 3.12 and Node 22.22+, 24.15+ or 26. Uses SQLite. Commands are PowerShell, from the repository root;
on macOS or Linux use `python3.12 -m venv .venv`, and `.venv/bin/` instead of `.venv\Scripts\`.

Backend:

    py -3.12 -m venv .venv
    .venv\Scripts\pip install -r backend\requirements.txt
    .venv\Scripts\python backend\manage.py migrate
    .venv\Scripts\python backend\manage.py runserver

Page, in a second terminal (then open http://localhost:4200):

    cd frontend
    npm ci
    npm start

## Using the dashboard

Open http://localhost:4200. Time is simulated: nothing moves until you press a button.

**Header.** The clock is the simulated time (UTC) and the policy in use.

| Button | What it does |
|---|---|
| **Load trace** | Resets, then loads the week of jobs from `data/01a_trace.csv` |
| **+10 min** | Moves the clock forward 10 minutes and handles everything that happens in that time |
| **Run to end** | Moves the clock until every job has finished and every node is stopped. The full trace takes a few minutes |
| **Reset** | Deletes all jobs, nodes and costs and starts a new simulation |

**Boxes.** Jobs in queue (waiting or running), nodes running, total cost, and the part of it that is idle cost.

**Submit a job.** Team, GPUs (1, 2, 4, 8), priority, estimated minutes (the only length the scheduler knows) and
actual minutes (simulation only: when the job really ends; empty means the same as the estimate).

**Tables.** *Queue*: each job, with `waiting` or the node it runs on, and a Cancel button. *Nodes*: type, owning
team, state (`starting` or `ready`) and GPUs used. *Cost per team*: GPU-hours, total cost, and how much of it was
busy time and idle time.

**Try it.** Press **Reset**, submit one job (team `vision`, 1 GPU, estimated 20 minutes), then press **+10 min**
a few times. You will see a node start, the job run on it, the job finish, and the node stop after its idle
minutes. The cost table shows the busy and idle cost of that node.

## Settings

`IDLE_MINUTES` (default 5): how long a node may sit idle before it is stopped. It applies to a
new simulation, so press **Reset** after changing it. For example, in PowerShell, before
`docker compose up` or `runserver`:

    $env:IDLE_MINUTES = "2"

## Tests

    cd backend
    ..\.venv\Scripts\pytest

    cd frontend
    npm test -- --watch=false

For PostgreSQL, run `docker compose up -d db`, then set
`$env:DATABASE_URL = "postgresql://postgres@127.0.0.1:5434/broker"` before the tests.

## Replay the trace

This deletes the current simulation.

    cd backend
    ..\.venv\Scripts\python manage.py replay --policy fair --policy fcfs

It can take a minute or more, longer on PostgreSQL.

## API

| Method and path | What it does |
|---|---|
| `POST /api/jobs` | Submit `team`, `gpus` (1, 2, 4, 8), `estimated_minutes`, optional `priority` (low, normal, high), `client_key` and `actual_minutes` (simulation only: how long the job really runs). 201 new, 200 if the key was used before. |
| `GET /api/jobs/{id}` | One job. |
| `POST /api/jobs/{id}/cancel` | Cancel a queued or running job. 409 if it has finished. |
| `GET /api/queue` | Waiting jobs. |
| `GET /api/nodes` | Nodes that are starting or ready. |
| `GET /api/sim` | Clock, policy and limits. |
| `POST /api/sim/advance` | `{"minutes": 1..20000}` |
| `POST /api/sim/run` | Run until nothing is left to happen. |
| `POST /api/sim/reset` | Delete everything. |
| `POST /api/sim/load-trace` | Reset, then load `data/01a_trace.csv`. |
| `GET /api/costs?from=&to=` | Cost, busy and idle cost and GPU-hours per team. |

## Main decisions

| Decision | Why | What it costs |
|---|---|---|
| Teams never share a node at the same time | Security: one team's data must not sit next to another team's job | More nodes, more idle GPUs |
| Queue order: waiting over 30 minutes, then priority, then the team using fewest GPUs, then oldest | Urgent work goes first, one team's burst does not take everything, and no job waits forever | More complex than first come, first served |
| High priority only changes the order; a running job is never stopped | No work is lost | An urgent job may have to wait |
| A node is stopped after 5 idle minutes (setting), but not before the 10 minutes already billed, unless the 10-node limit needs its place | Limits idle cost without throwing away paid time | Some jobs wait for a new node |
| A team pays for its nodes' startup and idle time; nodes that never start go to "overhead" | Someone is accountable for idle money, and no team caused a failed launch | A team may pay for a delay it did not cause |
| No interruptible nodes | Fewer failure cases to get right in the time available | Missed savings |

## What people around the service say

| Who | Weight | What I did |
|---|---|---|
| **Security:** teams must not share a machine at the same time | A hard rule | Each node belongs to one team. I accept the extra cost |
| **Finance:** a third of the bill is idle, who is accountable? | High | Idle nodes are stopped, and idle cost is reported per team. Idle is still about 36% in the replay |
| **ML engineers:** start within 10 minutes, cost does not matter | A goal, not a promise | A node alone takes 4 to 8 minutes to start. I keep no spare nodes, as that adds idle cost. Jobs started within 10 minutes: 50% (`vision`) to 98% (`forecast`) |
| **Platform team:** we cannot be paged every week | High for reliability | Refused launches are retried, dead nodes replaced, and a restart keeps everything. There is no alerting |

## Problems in the trace data

- **Two rows ask for 3 and 16 GPUs**, which no job may request. They are rejected and listed.
- **15 times are not in UTC** (`+01:00`, `-07:00`). All times are converted to UTC.
- **Rows are not in time order.** They are sorted after conversion.
- **13 rows repeat another row exactly.** They are kept: the file has no client key, so a repeat
  may be a real second submission.
- **Actual minutes often differ from the estimate**, and reach 2880 (two days). The scheduler
  never sees them; the simulator ends the job then, including failed and cancelled rows.

## Assumptions about the cloud

- A node takes 4 to 8 minutes to start; 3% never become ready and are dropped at 15 minutes.
- Each 10-minute window starts a "no capacity" burst with 3% probability, lasting 1 to 3
  windows. Launches are refused only during a burst.
- A fixed seed makes every replay repeat exactly.

## Replay analysis

One week of jobs (492 loaded, 2 rows rejected), one fake-cloud seed. All numbers:
[docs/replay-results.md](docs/replay-results.md).

| | fair | first come, first served |
|---|---|---|
| Total cost | 3504.62 | 3545.03 |
| Idle cost | 1251.87 | 1292.03 |

- **The queue order made little difference.** Fair was about 1% cheaper, mostly for
  `platform`. Waits were almost the same, and the longest waits for `vision` and `platform`
  were slightly worse with fair.
- **Waits differ a lot between teams.** `forecast`, `nlp` and `speech` started over 90% of jobs
  within 10 minutes. `platform` managed 76% and `vision` 50%.
- **About 36% of the money is idle cost.** `speech` wastes only 9%, while the other teams waste
  45% to 57%.
- **To try next:** a shorter idle time, and not always taking an 8-GPU node as a team's third
  node. Neither is tested yet.

## What was cut, and known limits

- Out of scope: interruptible nodes, preemption, login, real cloud calls, alerting.
- Estimated minutes are stored and shown, but not used to plan.
- The page lists waiting jobs only, so a running job can be cancelled through the API only.
- Jobs sent through the API or the page always succeed; only the trace has failed ones.
- Replaying the whole trace is slower on PostgreSQL: every event is several database calls.
- At the node limit, the idle node is stopped before the new launch; if the cloud then refuses,
  that node is already gone.
- The retry delay for a node type resets only after a successful launch of that type.
- The replay uses one seed, so it shows one possible week, not an average.
- Simultaneous duplicate submits rely on a database constraint; there is no two-thread test.
- Docker runs Django's development server.

## Next steps

- Use estimates when placing jobs.
- List running jobs on the page.
- Replay with several seeds.
- Make the scheduler faster and use a production web server.

## AI tools used

Claude Code wrote the code, tests and this README, following `docs/design.md` and
`docs/plan.md`.

## Hours worked

3-4 hours.
