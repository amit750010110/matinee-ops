# matinee-ops

Three models for Matinee, a film app, and one team that has to keep them working.

| model | what it does | where it comes from |
|---|---|---|
| churn | lists viewers likely to cancel, once a month | Machine Learning course, Phase 21 |
| tagger | names the genre of a film poster | Deep Learning course, Phase 18 |
| usher | answers viewers in words | Fine-Tuning course, Phase 20 (launch check: 2 of 6 gates) |

## What is true today

Written on 2027-01-01. Change it when it stops being true.

- churn: a new clone has no live model, because model files are not in Git. "The first release" below puts one
  there. After that every answer names the version that gave it.
- tagger: version 1 is recorded as live. Its model file comes from the Deep Learning course. Without that file the
  service refuses posters.
- usher: not live. Its launch check passes 2 gates of 6.
- Nothing runs unless somebody started it. "Watching on a schedule" keeps a round going while that computer is on.
- `.github/workflows/checks.yml` ran green on GitHub on 2027-01-01, on this finished version:
  https://github.com/amit750010110/matinee-ops/actions/runs/53180619205
  Afterwards we switched the workflow off there, so its nightly run is not happening. In your own copy it will run.
- Names in approvals and logs are typed. They are not proof of who typed them.
- The Readiness Score we claim is 5, the lowest of four areas (reports/readiness.md). The launch check
  counts only what it can open or run.

## Run it

Put the accepted months in `data/accepted/`, then, from this folder:

    python -m pip install --require-hashes -r requirements.lock
    python -m src.booth.pipeline
    python -m pytest -q

Run the pipeline twice: the second run must skip all four steps and print the same fingerprint.

## The first release

The gate compares a new model with the live one, so it cannot judge the first. The approval says that in writing:

    python -m src.booth.registry register
    python -m src.booth.registry approve churn 1 daniel "read the search in reports/readiness.md" "first release: nothing is live to compare with"
    python -m src.booth.registry promote churn 1 ira "first release"
    python -m src.booth.registry predict 2027-03

Every later version starts with `router try`, which asks the gate (see "Releasing safely").

## The pipeline

    python -m src.booth.pipeline          check, prepare, train, score
    python -m src.booth.pipeline train    one step, and what it needs
    dvc repro                             the same steps, as listed in dvc.yaml

A step runs again only if its files, its settings or the code changed. Outputs are in `data/work/`, which can be deleted.
If a run is killed, it leaves `data/work/lock` behind. Make sure no run is going, then delete that file.

When a new month arrives, check it before anything uses it:

    python -m src.booth.checks data/incoming/2027-01.csv

Accepted files go to `data/accepted/`, refused ones to `data/quarantine/` with the reason. Every answer is a line in reports/checks.csv.

Before a model goes out, ask the gate. This trains on March to May 2027 and judges on June. Today it says no, and
it is right to: the new model would reach no leaver on the Student plan. A "no" here is the check working.

    python -m src.booth.gate churn 2027-03 2027-05 2027-06

Any FAIL means no, and the exit code is 1. Two checks may be overruled, by somebody who did not train the model,
with a reason: add `waive groups daniel "why"`. Every judgement is a line in reports/gate.csv.
For Usher: `python -m src.booth.gate usher`.

## What runs on every change

`.github/workflows/checks.yml` holds four jobs. The two that carry a change to a model are listed here; the other two are about the prompt, further down. Its first green run on GitHub was on 1 January 2027.

- `quick`, on every pull request and push: installs the locked versions, runs the tests that need no data.
  The same on your computer: `python -m pytest -q -m "not data"`.
- `gate`, on main and every night: fetches the data, runs every test, asks the gate, and publishes the model
  only on a yes: `python -m src.booth.ci release 2027-02 2027-04 2027-05`. Until Phase 20 the months were March to May,
  judged on June, and the gate refused them.

Exit code 0 means published, 1 means the gate said no, 2 means nothing was judged.
Before you serve a released model, `python -m src.booth.ci pair release` says whether it was tested with this code.

## Before the first merge (settings, not files)

- Require a pull request with one review before a merge into `main`. Working alone? Nobody can approve
  their own pull request, so require only the check.
- Require the `quick` check. Do not require only `gate`: it is skipped on pull requests, and a skipped job shows as passed.
- Add the secret `DVC_REMOTE_URL`. Without it the `gate` job fails, on purpose.
- After every `dvc add`: `dvc push`, and commit the note. The runner knows only the months the notes name.

## The data

The data is not in Git. Git holds three short notes, `data/*.dvc`. The files are in a folder called `store`, beside
this project.

    python -m pip install dvc==3.68.0
    dvc pull data/accepted.dvc data/labels.dvc data/incoming.dvc

After you change a file: `dvc add data/accepted`, commit the note, `dvc push`, then `git push`.
To go back to March: `git checkout march`, then `dvc checkout`.

## Who to ask

- Models: Ira (Pune)
- Servers: Daniel (Nairobi)

## Which model is live

`models/<name>/` holds every version of a model, the one that is live, and who moved it.

    python -m src.booth.registry register                       # the first time: see "The first release"
    python -m src.booth.registry approve churn 2 daniel "what you checked"
    python -m src.booth.registry promote churn 2 ira "why you are doing this"
    python -m src.booth.registry predict 2027-01
    python -m src.booth.registry trace 2027-01 VIEWER_ID
    python -m src.booth.registry back churn ira "why"

Usher is registered and **not** live. Model files are not in Git.

## The service

    python -m src.booth.serve night 2027-06                    score a month tonight
    python -m uvicorn src.booth.serve:app --port 8000          answer requests

It needs the packages in deploy/requirements-serve.txt, and httpx 0.29.0 for its tests. Every answer names the version that gave it.
If the model is missing or slow, the answer comes from last night's table or from the rule, and says so.
`GET /health` asks whether the process is alive, `GET /ready` whether it can answer with the live version.
The poster tagger needs models/tagger/tagger.onnx from the Deep Learning course. Usher is not live and gets a 503.
Build the image from this folder, after the night job: docker build -f deploy/Dockerfile -t matinee-booth:1 .

## Features

`src/booth/features.py` is the only place that says what a model reads. Training and scoring both import it.

    python -m src.booth.features latest "2027-04-30 02:00"    write the table that scoring reads
    python -m src.booth.features compare                      work those values out again

`compare` exits with 1 if a served value cannot be repeated. On a Linux server this line in `crontab` would run it
every night at 03:00. We have not installed it anywhere:

    0 3 * * *  cd /srv/matinee-ops && python -m src.booth.features compare

`data/events.csv` holds viewing events with two times: when it was watched and when it arrived.
`hours_30d` is not a column of the live model. It gets in only through the gate, like any other change.
If you edit `features.py`, registered churn models are refused until you register and gate them again.

## Releasing safely

`src/booth/router.py` decides who gets which version. A release goes shadow, 1%, 5%, 25%, 100%.

    python -m src.booth.router switch model ira "why"
    python -m src.booth.router try 2027-03 2027-05 2027-06 ira "why"
    python -m src.booth.router step ira "why"
    python -m src.booth.router answer 2027-06
    python -m src.booth.router stop ira "why"

The kill switch is `models/churn/switch.json`: `model`, `rule` (away 21 days or more) or `none`. A missing or damaged
file means the rule. Anyone on call may move it to `rule` or `none`; back to `model` needs a second person's yes,
which the program does not check. Every change is a line in reports/router.csv.

The service obeys the same files: the switch first, then the challenger's share of viewers (send the viewer as `?id=`).
In a container these files must be a shared folder. A copy baked into the image never hears about a change.
The automatic stop judges a month's file (`answer`). Nothing judges the service's own answers yet.

## Watching

`src/booth/watch.py` has four watchers. The service now writes one line for each answer and each refusal to
`reports/served/<month>.jsonl`. A line holds the viewer id, the version, the score and the time. It never holds the
columns. The ids are personal data: the folder is not in Git, and a deletion request covers it too.

    python -m src.booth.watch night 2027-07 2027-07-31     the month being served, and today
    python -m src.booth.watch alive                        did the watcher run in the last 26 hours?

Each alarm says page, ticket or log, and what to do. Exit code 0 is quiet, 1 wants a person, 2 means a watcher
could not look. Lines collect in reports/watch.csv.

"Watching on a schedule" below starts a round by itself. On a Linux server these `crontab` lines are another way
(the schedule of Phase 5). We have not installed them:

    0 4 * * *  cd /srv/matinee-ops && python -m src.booth.watch night "$(date +\%Y-\%m)" "$(date +\%F)"
    0 9 * * *  cd /srv/matinee-ops && python -m src.booth.watch alive

A watcher cannot report that it never started. Run `alive` from another machine, with the folder shared.

## Retraining

`src/booth/retrain.py` decides. Run it after each month's answers arrive (on Matinee, about the 12th).

    python -m src.booth.retrain run 2027-07-12 ira "monthly"
    python -m src.booth.retrain age 2027-07-12

It learns from the last 6 answered months and judges on the newest one. A yes from the gate puts a challenger in
shadow; a person steps it up with router.py. It never moves live by itself. Exit code 0: fine. 2: the gate said no.
3: call a person. 1: it failed. `never_learn.csv` (month, who, why) lists months no model may learn from.
Every run is a line in reports/retrain.csv, and the age comparison is in reports/age.csv.

## When something goes wrong

Start at `runbooks/README.md`: find the sign, open one page. Afterwards write the incident down in
`reports/incidents/`: what happened, who it touched, every cause, what luck did, and few actions with a name and a date.

## Prompts and models

A prompt version is the text, the model, the settings and the tools, kept under `models/usher-prompt/`.
`best` points at the highest scorer. Nothing points `live` at anything: Usher failed its launch check.

    python -m src.booth.registry prompts
    python -m src.booth.retire                  # the hosted models on our list, against a dated table
    python -m evals.nightly --url <server>      # the same twelve questions, against the answers on record

The nightly job in `.github/workflows/checks.yml` calls no provider, and
it judges no answer until the repository has the address of a server to ask (`USHER_URL`): that night is red.

## Traces

`src/booth/trace.py` records what happened inside one request: a span for the request and one for each step,
with its time, its status and its error. Private details are masked before anything is written.

    python -m src.booth.trace keep data/traces.jsonl    mask the recorded requests, keep some of them
    python -m src.booth.trace show q102                 one kept request, step by step
    python -m src.booth.trace prune 2027-03-20 30       drop traces older than 30 days

Kept: every error, every slow request (6 seconds in all, or a search over 1 second), and one in ten of the rest,
chosen by a hash of the trace id. `weight` says how many requests a kept one stands for: count with it.
`logs/` is not in Git. It holds viewer ids and what viewers typed, so decide who may read it, and prune it.
Masking finds shapes (e-mail, phone, card and bank numbers) and the `Rights:` line of our film notes.
A name inside a sentence stays.

The nightly questions are traced. Nothing in this project serves Usher to viewers yet, so the 200 records in
`data/traces.jsonl` are the only viewer requests, and the churn service in `serve.py` is not traced.

## The gate

A change to the prompt or the model records the 40 golden cases again, and the gate reads the recording.

    python -m evals.gate evals/answers/best.json
    python -m evals.gate evals/answers/brief.json --against evals/answers/best.json
    python -m evals.judge                       # how far the judge's verdicts can be believed
    python -m evals.live data/traces.jsonl      # a daily sample, and what to turn into cases

The settings are at the top of `evals/gate.py`: `BAR = 0.90` of all cases and of the hidden ones before viewers
see an answer, and `MAY_LOSE = 0` cases that may stop passing. Change them with a reason written here, before the
next result. A new recording made with another prompt than the one on disk is not judged.

**Who may hold a release.** Daniel or Ira, with one example of what worries them. The other answers within two
working days, in the pull request, and the release waits until then. A worry that proves right becomes a golden case.

The `prompt-gate` job in `.github/workflows/checks.yml` replays a recording:
it cannot call the model. Record `evals/answers/candidate.json` yourself and commit it with the change.

## One door to every language model

Every call goes through `src/booth/gateway.py`. A test fails if another module in `src/booth` uses `urllib.request`.

`gateway.py` needs PyYAML, so `requirements.lock` has one more package: install from it again.

    python -m tests.gateway_drill     # an outage, a burst and an empty budget, against stand-ins on this machine

Routes, retries and team budgets are in `gateway.yaml`, not in `params.yaml`: the pipeline refuses settings it does not
know. The addresses there are stand-ins: no provider account exists yet. One process only: two copies of the
door would each count their own budget.

## Who may release, and what we keep

A first move to live needs a second person (`registry approve`), and `reports/trail.jsonl` records each step in
a chain of hashes. Keep its last mark somewhere else.

    python -m src.booth.trail                                  is the log unbroken?
    python -m src.booth.forget VIEWER_ID APP_ID --who daniel   delete one viewer, then count what is left
    python -m src.booth.gate rules                             is any forbidden column read?

Owners, retention, licences and the bill are in `reports/audit.md`.

## Serving and load (Phase 19)

    python deploy/loadplan.py write    # reports/load-plan.md from deploy/load.json

Usher is not live. The plan says what serving it would take: memory, copies and the monthly bill at list prices.
Change a number in `deploy/load.json` and run it again.

**When we would move to Kubernetes** (one sign is enough to talk about it): a service needs two or more copies released
without downtime; three or more services share a few GPUs; someone was woken because a dead process stayed dead; or the
company already runs a cluster, with people who look after it.

## Watching on a schedule

Two windows, on a computer that stays on. In the second one, set `PREFECT_API_URL=http://127.0.0.1:4200/api` first.

    python -m pip install prefect==3.9.9
    python -m prefect server start
    python -m src.booth.schedule 86400

Every 86,400 seconds (a day) a round judges what landed in `data/inbox/`, runs the four watchers and asks
`retrain.py` whether to train. It adds one line to `reports/watch-log.csv`. When a person is wanted it writes why in
`reports/ALARM.txt`: read it, act, delete it. Nothing sends that file anywhere, so somebody has to open it.

The schedule stops when the computer sleeps or a window closes, and it cannot tell you so. Run
`python -m src.booth.watch alive` from another machine. One round by hand: `python -m src.booth.nightly`.

## The launch check

    python -m src.booth.launch

It runs or opens the proof of every claim in `reports/readiness.csv`, then says for each model whether it may serve.
Exit code 0: all three may. 1: somebody may not. 2: a proof is missing. It tunes nothing.
