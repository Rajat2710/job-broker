# Job Broker: design

A service that takes jobs from teams, places them on rented GPU machines (nodes), stops idle
machines and reports cost per team. Nothing really runs: a simulated clock and a fake cloud
stand in. Stack: Django + DRF, PostgreSQL (SQLite fallback), Angular.

## Fixed rules

- Job: team, gpus (1, 2, 4, 8), estimated minutes, priority (low, normal, high).
- The same client key twice never creates two jobs.
- queued -> running -> succeeded | failed | cancelled. Cancel works while queued or running.
- A job runs on one node; jobs share a node if GPUs are free.
- Nodes: gpu-s 1 GPU 1.00/h, gpu-m 4 GPUs 4.50/h, gpu-l 8 GPUs 8.50/h. At most 10 alive.
- Startup 4-8 min. About 3% never become ready (reported after 15 min). Launches can be
  refused (no capacity), usually in bursts.
- Billed from launch, per second, 10-minute minimum per node.
- The scheduler sees only the estimate; the simulator ends a job after its actual minutes.
- GPU-hours = GPUs requested x hours run.
- After a restart, time resumes where it stopped and nodes are still alive and billing.
- Simulated clock only, no sleeping.

## Main decisions

| # | Decision | Why | Cost of it |
|---|---|---|---|
| D1 | Teams never share a node at the same time | Security concern | More nodes |
| D2 | Order: priority, then team using fewest GPUs, then oldest | Fairness during bursts | More complex than FCFS |
| D3 | High priority never stops a running job | No lost work | Urgent jobs may wait |
| D4 | Stop a node after 5 idle minutes (setting) | Limits idle cost | Some cold starts |
| D5 | The node's team pays for startup and idle; failed launches go to "overhead" | Accountability ("platform" is a real team) | A team may pay for delay it did not cause |
| D6 | No interruptible nodes in version 1 | Fewer failure cases | Missed savings |

## Detailed rules

- P1: A node belongs to one team for its whole life.
- P2: New node size: smallest type holding that team's waiting (unplaced) GPUs; gpu-l if the
  team already has 2 or more live nodes, or the demand is over 8.
- P3: Launch refused: retry after 1, 2, 4, then every 8 minutes.
- P4: Node never ready: drop it at 15 minutes and launch again; jobs stay queued.
- P5: A job waiting over 30 minutes goes first. While it cannot be placed, nothing else takes a
  new node slot, and no other job of its team is placed.
- P6: At the node limit, with a job waiting that needs a new node, stop an idle node at once.
- P7: Otherwise do not stop a node younger than 10 minutes (already billed).
- P8: A client key is unique per team.
- P9: A failed job is not retried.
- P10: At the same instant: finishes and ready nodes, then timers, then arrivals. Randomness is
  derived from a fixed seed, so a replay repeats exactly and survives restarts.
- P11: Estimates are stored and shown, not yet used to plan.

## Fake cloud assumptions

- Boot time uniform 4-8 minutes; 3% of launches never ready.
- Capacity bursts: each 10-minute window starts a burst with 3% probability, lasting 1-3 windows.

## Trace

`data/01a_trace.csv`, 494 rows. Reject gpus outside {1,2,4,8} and list them. Convert times to
UTC and sort. Keep repeated rows (there is no client key). The `outcome` column is how the job
ends after `actual_minutes`, including `cancelled`.

Report per team: wait p50, p90, p95, max; share started within 10 minutes; GPU-hours; cost and
idle cost. Plus total cost. Compare "fair" (D2 + P5) with "fcfs" (arrival order only; all other
rules the same).

## Out of scope

Interruptible nodes, preemption, login, real cloud calls, alerting.
