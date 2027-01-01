# Audit, after Phase 20

What Matinee runs, who answers for it, what it keeps about people, and what it costs. Checked on 2027-01-01.
Nothing here is legal advice.

## Owners

| model | owner | second | live move needs both |
|---|---|---|---|
| churn | Ira | Daniel | yes |
| tagger | Daniel | Ira | no: its worst mistake is a wrong tag that an editor can change |
| usher | Ira | Daniel | yes |
| usher-prompt | Ira | Daniel | no: it reaches nobody while usher is not live |

The names are typed. They are not proof of who typed them: anyone who can edit these files can write any name.
The real control is who may push to the repository and who may sign in to the machine that serves.

## Approvals

    python -m src.booth.registry approve churn 2 daniel "what you checked"
    python -m src.booth.trail                  is the log unbroken?

An approval is a file in `models/<name>/approvals/`, tied to that version's record, and one line in
`reports/trail.jsonl`. Moving back to a version that was live before needs one person.

## What we keep about viewers

| what | where | kept | our reason |
|---|---|---|---|
| monthly files | data/, the DVC cache and remote | while a model we may return to was trained on them | to rebuild that model |
| offers decided | reports/predictions/ | 12 months | late answers |
| requests served | reports/served/ | 12 months | late answers |
| kept traces | logs/traces.jsonl | 30 days | to look into a bad answer |
| deleted ids, hashed | reports/forgotten.txt | for good | so that nobody comes back by mistake |

These periods are our own choice. Only the trace one has a command (`python -m src.booth.trace prune`).
A person runs it.

Deletion is a job with a check:

    python -m src.booth.forget VIEWER_ID APP_ID --who daniel     delete, then count again
    python -m src.booth.forget --check                       has anyone deleted come back?

Never write a real id in a document: the first run found ours in three of them.

It cannot reach Git history, the DVC remote, backups, a provider or a trained model. It says so each time.

## Columns never read

viewer, household, cancel_reason, cancelled. `python -m src.booth.gate rules` checks them, and so does every build.

## Licences

Read from each installed package's own metadata, 2027-01-01.

| part | licence |
|---|---|
| Usher's base model, Qwen3-0.6B | Apache 2.0 |
| churn model, poster tagger, their made-up data | ours |
| pandas, NumPy, scikit-learn, joblib, uvicorn, httpx | BSD 3-Clause (NumPy bundles parts under others) |
| FastAPI, Pydantic, PyYAML | MIT |
| DVC | Apache 2.0 |

## One month's bill

The hours, prices and shares are made up. Rs 300 for each leaver reached is Phase 13's assumption, and churn's worth
counts them against sending no offers at all.
An hour is Rs 1,500. The shared Rs 18,900 (platform care Rs 12,000, machine Rs 6,000, storage Rs 900) is
split by use: churn 20%, tagger 10%, usher 70%.

| model | own hours | own | shared | bill | worth | left |
|---|---|---|---|---|---|---|
| churn | 2 | 3,000 | 3,780 | 6,780 | 18,475 | +11,695 |
| tagger | 3 | 4,500 | 1,890 | 6,390 | 3,000 | -3,390 |
| usher | 6 | 9,000 | 13,230 | 22,230 | 0 | -22,230 |

The tagger costs more than it saves, even before any shared cost. Usher is not live, so it is worth nothing yet.

## Open

- The release for May 2027 now says no: the new model would reach no leaver on the Student plan (the live one
  reaches 59%). The 0.5 limit in `gate.py` was chosen after seeing these numbers.
- So the `gate` job on GitHub is red on those months, and stays red until somebody picks a release that passes
  (February to April does). It first refused on 2027-01-01.
- India's DPDP Rules, from May 2027, ask for some logs and personal data to be kept at least one year. Our
  30 days for traces may be too short for a viewer in India. Ask a lawyer.
- The second DVC remote from the Phase 3 drill ("old-laptop-backup") is listed nowhere and held copies.
