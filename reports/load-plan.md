# Load plan: Usher

Usher is **not live**: its launch check says no. This page is what serving it would take.
Made by `python deploy/loadplan.py write` from `deploy/load.json`.

| | |
|---|---|
| subscribers | 200,000 |
| messages a subscriber sends in a month (assumed) | 6 |
| requests a second, average | 0.46 |
| requests a second, peak planned for | 4.6 |
| conversations one card can hold at 1,024 tokens each | 35 |
| requests a second one copy may carry | 1.9 |
| copies needed for the load | 3 |
| copies we would run, with the spare | 4 |
| rented cards, a 30-day month, on all the time | $1,152 |
| the same tokens bought from a hosted model | $34.44 |

The hosted model is a different, larger model than Usher, so the last line compares bills, not answers.
Prices are list prices with their date in `deploy/load.json`. Nothing was rented or bought.

**Measure again** when the model, the prompt, the server or the card changes.
