# Readiness Score, after Phase 8

The ML Test Score (Breck and others, 2017): 28 tests in four areas,
half a point by hand, one when it runs by itself. The score is the lowest area.

| area | points out of 7 |
|---|---|
| Data | 2 |
| Model | 4 |
| Infrastructure | 5 |
| Monitoring | 0 |

**Score: 0**

## What earned the points

- Model, 0.5: the code is in Git, and nobody reviews it (README.md)
- Model, 0.5: the settings were searched once, by hand (below)
- Infrastructure, 0.5: run twice by hand, same fingerprint 0ed9b8eb4a7a1f64 (src/booth/pipeline.py)
- Infrastructure, 0.5: the whole run, from checking to scores, started by one command, by hand (src/booth/pipeline.py)
- Data, 1: every file is checked as it lands (src/booth/checks.py)
- Model, now 1: no merge without a review and a green run. WRITTEN, NOT ON: a repository setting, no repository yet
- Model, now 1: the workflow runs the gate: the simple rule and the agreed groups. NOT YET RUN by GitHub
- Infrastructure, now 1: training twice is compared on every change (tests/test_small_run.py). NOT YET RUN by GitHub
- Infrastructure, now 1: the model code's tests run on every change (tests/). NOT YET RUN by GitHub
- Infrastructure, now 1: a small run end to end on made-up rows. NOT YET RUN by GitHub
- Infrastructure, now 1: a model that fails the gate is not published (src/booth/ci.py, run on the laptop)
- Model, 0.5: the gate wants a model to beat "longest away leaves first" (src/booth/gate.py)
- Model, 0.5: every plan, city, device and the new viewers, each with 15 leavers or more (src/booth/gate.py)
- Model, 0.5: groups compared and written up (below)
- Infrastructure, 0.5: a person runs the gate before a model goes out (src/booth/gate.py)
- Data, 0.5: trained without each column, one at a time (below)
- Data, 0.5: one made-up viewer, V210005, deleted from every version, by hand, as a drill on a copy.
  Before: 11 rows in 10 data files, and 9 files each in the cache and the store. After: 0, 0 and 0.
  Price: the March version can no longer be rebuilt, and a second remote nobody listed still held 9 files.

## The search

Learnt on January to September 2026, judged on October to December.

| C | AUC | log loss |
|---|---|---|
| 0.001 | 0.804 | 0.2464 |
| 0.01 | 0.862 | 0.2133 |
| 0.1 | 0.872 | 0.2024 |
| 1 | 0.871 | 0.2024 |
| 10 | 0.871 | 0.2024 |
| 100 | 0.871 | 0.2024 |

From C = 0.1 upwards the AUC moves by 0.001 at most, so we keep C = 1.

## Cheapest next points

One test done by hand and written up in Monitoring would lift the score from 0 to 0.5.

## Added in Phase 6

- Infrastructure, 0.5: from one prediction back to its data, by hand (python -m src.booth.registry trace).
- Infrastructure, 0.5: move the live pointer back (python -m src.booth.registry back). Nobody is told automatically.
## Without each column

The live model (2026, January to November), AUC with all ten columns: 0.861 on December 2026, 0.760 on June 2027.

| left out | December 2026 | June 2027 |
|---|---|---|
| plan | -0.128 | -0.055 |
| days_since_visit | -0.038 | -0.025 |
| hours_watched | -0.035 | -0.038 |
| payment_failures | -0.012 | -0.026 |
| support_tickets | -0.003 | -0.004 |
| city | +0.004 | -0.011 |
| age | 0.000 | -0.006 |
| fee | 0.000 | +0.003 |
| profiles | -0.001 | +0.001 |
| device | +0.002 | +0.001 |

Four columns clearly earn a place in both months. City and age earn nothing in December and something in June,
after a rival opened in Nairobi. Fee, profiles and device earn next to nothing. We keep all ten for now.

## Who gets the offers

The live model on June 2027. An offer goes to a chance above 0.20.

| group | viewers | offered | leavers | leavers reached |
|---|---|---|---|---|
| Nairobi | 163 | 20% | 44 | 14 |
| Pune | 230 | 14% | 17 | 11 |
| Student plan | 288 | 42% | 17 | 10 |
| 25 and under | 582 | 25% | 67 | 22 |
| 26 to 40 | 1,019 | 9% | 76 | 30 |

Nairobi has the most leavers and reaches about one in three. Students get offers far more often than they leave.
We have not judged whether either is unfair. Ira and Daniel take both to the product team.
## About the points from Phase 8

The paper gives a full point to a test that runs by itself. Ours are written to run by themselves and have run only
when a person started them. Until the first green run on GitHub, read those six points as promised, not earned.
