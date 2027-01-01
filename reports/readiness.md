# Readiness Score, after Phase 21

The ML Test Score (Breck and others, 2017): 28 tests in four areas,
half a point by hand, one when it runs by itself. The score is the lowest area.

| area | points out of 7 |
|---|---|
| Data | 5 |
| Model | 5.5 |
| Infrastructure | 6.5 |
| Monitoring | 6.5 |

**Score: 5**

## What earned the points

- Model, 0.5: the code is in Git, and nobody reviews it (README.md)
- Model, 0.5: the settings were searched once, by hand (below)
- Infrastructure, 0.5: run twice by hand, same fingerprint 0ed9b8eb4a7a1f64 (src/booth/pipeline.py)
- Infrastructure, 0.5: the whole run, from checking to scores, started by one command, by hand (src/booth/pipeline.py)
- Data, 1: no file gets into data/accepted without passing the rules (src/booth/checks.py)
- Model, now 1: no merge without a review and a green run. GitHub refused a broken pull request
  on 2027-01-01. The demo repository has one member, so there the review is a rule on paper
- Model, now 1: the workflow runs the gate: the simple rule and the agreed groups
- Infrastructure, now 1: training twice is compared on every change (tests/test_small_run.py)
- Infrastructure, now 1: the model code's tests run on every change (tests/)
- Infrastructure, now 1: a small run end to end on made-up rows
- Infrastructure, now 1: a model that fails the gate is not published (src/booth/ci.py)
- Model, 0.5: the gate wants a model to beat "longest away leaves first" (src/booth/gate.py)
- Model, 0.5: every plan, city, device and the new viewers, each with 15 leavers or more (src/booth/gate.py)
- Model, 0.5: groups compared and written up (below)
- Infrastructure, 0.5: a person runs the gate before a model goes out (src/booth/gate.py)
- Data, 0.5: trained without each column, one at a time (below)
- Data, 0.5: one made-up viewer deleted from every copy we knew of, by hand, as a drill on a copy.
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

Data is the lowest area. Its half points become whole ones when the step starts by itself, not when there is more code.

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
after a price test in Nairobi. Fee, profiles and device earn next to nothing. We keep all ten for now.

## Who gets the offers

The live model on June 2027. An offer goes to a chance above 0.20.

| group | viewers | offered | leavers | leavers reached |
|---|---|---|---|---|
| Nairobi | 163 | 20% | 44 | 14 |
| Pune | 230 | 14% | 17 | 11 |
| Student plan | 288 | 42% | 17 | 10 |
| 25 and under | 604 | 25% | 71 | 25 |
| 26 to 40 | 1,019 | 9% | 76 | 30 |

Nairobi has the most leavers and reaches about one in three. Students get offers far more often than they leave.
We have not judged whether either is unfair. Ira and Daniel take both to the product team.
## About the points from Phase 8

The paper gives a full point to a test that runs by itself. These ran by themselves on GitHub on 1 January 2027: red
three times because of a missing address and our own data notes, then green. One day of runs is a start, not a habit.

## Added in Phase 9

- Monitoring, 0.5: a request with a missing column, a wrong type or an impossible number is refused. Nobody counts the refusals yet (src/booth/serve.py).
- Monitoring, 0.5: the poster's colour planes in serving are checked against the training rule, by a test a person runs (tests/test_serve.py).

## Added in Phase 10

- Data, 0.5: what each column costs and how old it is (the table below).
- Data, 0.5: one definition, in one file, used to train and to score (src/booth/features.py).
- Data, 1: that file is tested on every change (tests/test_features.py).
- Monitoring: served values can be worked out again and compared (src/booth/features.py compare). The README gives
  the line that would run it every night. We have not installed it, so a person still runs it.

## What each column costs

The live churn model on December 2026 (2,000 viewers, AUC 0.861, 221 offers). The column is blanked at scoring time,
as if it had not arrived.

| column | blank in the file | AUC | offers | viewers whose offer changes | how old when scored |
|---|---|---|---|---|---|
| plan | 0 | -0.269 | 426 | 505 | the month's file |
| hours_watched | 103 | -0.049 | 452 | 311 | the month's file |
| days_since_visit | 0 | -0.046 | 160 | 93 | the month's file |
| payment_failures | 0 | -0.013 | 181 | 40 | the month's file |
| support_tickets | 0 | -0.003 | 198 | 23 | the month's file |
| city | 0 | +0.004 | 236 | 25 | the month's file |
| fee | 0 | -0.001 | 231 | 10 | the month's file |
| profiles | 0 | -0.001 | 263 | 42 | the month's file |
| device | 0 | +0.001 | 254 | 33 | the month's file |
| age | 75 | 0.000 | 220 | 13 | the month's file |

hours_30d (not in the model yet) comes from the nightly table, and scoring refuses it after 48 hours.

## Added in Phase 11

- Infrastructure, 1: every release starts in shadow and then 1% of viewers (src/booth/router.py).
- Infrastructure, 0.5 more: an automatic stop, and a rollback that looks at who is answering (src/booth/router.py).
- Model, 0.5: one A/B test written up (below). Its viewers and its effect are made up.

## An A/B test, written up

One number agreed before: the share still subscribed after 28 days. June 2027, split by a hash of the viewer.

| group | viewers | still here |
|---|---|---|
| no offers | 985 | 91.8% (+/- 1.7) |
| offers from the live model | 1,015 | 92.8% (+/- 1.6) |

The gap is 1 point and the error bars overlap: this test is too small to answer. The effect in it (a free week
keeps 3 in 10 of the leavers who get it) was made up, so that there was something to measure. A real test
needs the product team and far more viewers.

## Added in Phase 12

All five are in src/booth/watch.py, each with a test in tests/test_watch.py. One command runs them all, but a person
types it. That is half a point each. They become whole points when a schedule starts the command.

- Monitoring, still 0.5: live data obeys the rules (the month's file is checked, refusals and blanks are counted).
- Monitoring, still 0.5: served values are worked out again and compared.
- Monitoring, 0.5: a blank or impossible score pages.
- Monitoring, 0.5: time and memory are followed by version.
- Monitoring, 0.5: late answers are joined by the month predicted, and small groups are looked at.

Not watched yet: the age of the live model (Phase 13), changes in what we depend on (Phase 15), the tagger's
answers, and whether a free week keeps anyone.

## Added in Phase 13

- Model, 0.5: every retrain run compares the live model with a fresh one (src/booth/retrain.py, reports/age.csv).
- Monitoring, 0.5: a live model more than 6 months behind makes the run exit 3 and say so (src/booth/retrain.py).

Half a point each, not one: a person starts retrain.py. Nothing in this project runs it by itself yet.

## Added in Phase 14

No points. None of the 28 tests asks for a runbook or a post-mortem. We wrote them because a score says how likely
trouble is, and says nothing about what a tired person does when it comes.

## Added in Phase 15

- `evals/`: twelve validation messages, the answers a person kept, and a program that says which answers
  changed, and refuses to pass when there are none. Half a point for Monitoring: a person starts it by hand.
- Why not a whole point: the night job has no server to ask, so it is red and judges nothing. GitHub ran it
  once, with the button, on 2027-01-01. Twelve questions is a smoke alarm, not a score.
- `prompts/providers.csv` and `src/booth/retire.py`: retirement dates, each with the day it was read.

## Added in Phase 16

No points. A trace helps a person take one strange answer apart, which is test i5, and we already count it by hand
(half a point, Phase 6). It starts nothing by itself: a person reads the log. The score stays 3.5.

## Added in Phase 17

- `evals/`: code checks, a gate over the 40 golden cases, a measured judge and a daily sample. No point is earned:
  the table of 28 tests this score follows has none for a language model's answers. The score stays as it was.
- The gate says no to Usher. That is recorded here and nothing is tuned to change it.

## Added in Phase 18

- `src/booth/gateway.py`: retries with a breaker, a second provider, team budgets, a cache that knows who asks.
- No points. None of the 28 tests asks for it, so the score stays where it was.

## Added in Phase 19

No points. `deploy/loadplan.py` and its tests turn the load numbers into a plan, but no server is running, so there
is nothing new to prove.

## Added in Phase 20

- Data, 1 more: forbidden columns fail every build (tests/test_audit.py, src/booth/gate.py).
- Model, 0.5 more: the release itself compares who gets offers in each group, and refuses (src/booth/gate.py).

GitHub ran both on 2027-01-01, and the second refused a release there. Deletion is one command now, and it fails
if a copy is left (src/booth/forget.py), but a person starts it: still half a point. Monitoring is still the lowest
area. The score stays 3.5.

## Added in Phase 21

- `src/booth/nightly.py` and `schedule.py`: a schedule starts the watchers and the retrain check. We ran it for about
  70 minutes on one laptop. Six monitoring tests now count as whole points: they run by themselves, as long as that computer stays on.
- `src/booth/launch.py`: opens or runs the proof of every claim in reports/readiness.csv, and counts only what it sees.

The score is 5. The lowest area: Data.
