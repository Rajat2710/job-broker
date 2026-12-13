# Replay results

From the `backend` folder: `python manage.py replay --policy fair --policy fcfs`.
Same fake-cloud seed (1) for both, so this is one possible week, not an average.

## fair
Loaded 492 jobs, rejected 2: line 88: gpus=3 (team nlp); line 393: gpus=16 (team nlp).
The last event is at 2025-03-09 19:12 UTC.
| team | p50 | p90 | p95 | max | started within 10 min | GPU-hours | cost | idle cost |
|---|---|---|---|---|---|---|---|---|
| forecast | 0 | 7 | 8 | 11 | 98% | 167.58 | 409.92 | 231.68 |
| nlp | 4 | 8 | 8 | 20 | 96% | 370.40 | 711.87 | 316.96 |
| overhead | - | - | - | - | - | 0.00 | 2.12 | 2.12 |
| platform | 4 | 40 | 59 | 60 | 76% | 194.45 | 436.40 | 219.34 |
| speech | 6 | 8 | 23 | 35 | 91% | 985.60 | 1151.68 | 103.00 |
| vision | 16 | 65 | 69 | 75 | 50% | 385.67 | 792.62 | 378.77 |

Total cost: 3504.62 (idle 1251.87). Waits are in minutes.
## fcfs
Loaded 492 jobs, rejected 2: line 88: gpus=3 (team nlp); line 393: gpus=16 (team nlp).
The last event is at 2025-03-09 19:11 UTC.
| team | p50 | p90 | p95 | max | started within 10 min | GPU-hours | cost | idle cost |
|---|---|---|---|---|---|---|---|---|
| forecast | 0 | 8 | 10 | 16 | 95% | 167.58 | 408.68 | 230.44 |
| nlp | 4 | 8 | 8 | 20 | 96% | 370.40 | 717.67 | 322.76 |
| overhead | - | - | - | - | - | 0.00 | 2.12 | 2.12 |
| platform | 4 | 39 | 55 | 56 | 76% | 194.45 | 473.79 | 256.48 |
| speech | 6 | 8 | 23 | 35 | 91% | 985.60 | 1152.39 | 103.71 |
| vision | 16 | 65 | 69 | 72 | 50% | 385.67 | 790.36 | 376.51 |

Total cost: 3545.03 (idle 1292.03). Waits are in minutes.
