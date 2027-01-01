# matinee-ops

Three models for Matinee, a film app, and one team that has to keep them working.

| model | what it does | where it comes from |
|---|---|---|
| churn | lists viewers likely to cancel, once a month | Machine Learning course, Phase 21 |
| tagger | names the genre of a film poster | Deep Learning course, Phase 18 |
| usher | answers viewers in words | Fine-Tuning course, Phase 20 (launch check: 2 of 6 gates) |

## What is true today

- Nothing runs by itself. A person starts everything.
- The churn server answers like `model_final_v2 (1).pkl`. Nobody wrote down why.
- The code is in Git. Nobody reviews it.
- The Readiness Score is 0. See reports/readiness.md.

## Run it

Put the accepted months in `data/accepted/`, then, from this folder:

    python -m pip install --require-hashes -r requirements.lock
    python -m src.booth.pipeline
    python -m pytest -q

Run the pipeline twice: the second run must skip all four steps and print the same fingerprint.

## The pipeline

    python -m src.booth.pipeline          check, prepare, train, score
    python -m src.booth.pipeline train    one step, and what it needs
    dvc repro                             the same steps, as listed in dvc.yaml

A step runs again only if its files, its settings or the code changed. Outputs are in `data/work/`, which can be deleted.
If a run is killed, it leaves `data/work/lock` behind. Make sure no run is going, then delete that file.

When a new month arrives, check it before anything uses it:

    python -m src.booth.checks data/incoming/2027-01.csv

Accepted files go to `data/accepted/`, refused ones to `data/quarantine/` with the reason. Every answer is a line in reports/checks.csv.

Before a model goes out, ask the gate. This trains on March to May 2027 and judges on June:

    python -m src.booth.gate churn 2027-03 2027-05 2027-06

Any FAIL means no, and the exit code is 1. Two checks may be overruled, by somebody who did not train the model,
with a reason: add `waive groups daniel "why"`. Every judgement is a line in reports/gate.csv.
For Usher: `python -m src.booth.gate usher`.

## What runs on every change

`.github/workflows/checks.yml` has two jobs. It has not run on GitHub yet.

- `quick`, on every pull request and push: installs the locked versions, runs the tests that need no data.
  The same on your computer: `python -m pytest -q -m "not data"`.
- `gate`, on main and every night: fetches the data, runs every test, asks the gate, and publishes the model
  only on a yes: `python -m src.booth.ci release 2027-03 2027-05 2027-06`.

Exit code 0 means published, 1 means the gate said no, 2 means nothing was judged.
Before you serve a released model, `python -m src.booth.ci pair release` says whether it was tested with this code.

## Before the first merge (settings, not files)

- Require a pull request with one review before a merge into `main`.
- Require the `quick` check. Do not require only `gate`: it is skipped on pull requests, and a skipped job shows as passed.
- Add the secret `DVC_REMOTE_URL`. Without it the `gate` job fails, on purpose.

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

    python -m src.booth.registry register
    python -m src.booth.registry promote churn 1 ira "why you are doing this"
    python -m src.booth.registry predict 2027-01
    python -m src.booth.registry trace 2027-01 V210001
    python -m src.booth.registry back churn ira "why"

Usher is registered and **not** live. Model files are not in Git.
