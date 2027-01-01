# Runbooks

One page for each sign. Find the sign, open one page, go down it.

| the sign | page |
|---|---|
| far too many offers, or the router stopped a release | [too-many-offers.md](too-many-offers.md) |
| the checks say stop | [file-stopped.md](file-stopped.md) |
| answers say `rule` or `night table` | [answers-from-the-rule.md](answers-from-the-rule.md) |
| answers are blank | [answers-blank.md](answers-blank.md) |

## Before your first night

You need the folder that holds `models/` (the copy the service reads), and the address of the data store
(`DVC_REMOTE_URL`, a secret). Check both on a quiet day. Daniel gives them out.

A fresh clone has no models. There `router status` shows `live None`, and the way back says nothing was ever live.

## To practise on a clone

    python -m src.booth.registry register
    python -m src.booth.registry approve churn 1 daniel "practice" "first version: nothing to compare with"
    python -m src.booth.registry promote churn 1 ira "practice"
    python -m src.booth.router switch model ira "practice"
    python -m src.booth.router try 2027-02 2027-04 2027-05 ira "practice"

These three months pass every check. March to May is refused (`reports/audit.md`, under Open).
