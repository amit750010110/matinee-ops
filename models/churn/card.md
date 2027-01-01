# Churn model card

**What it does:** gives each viewer a chance of cancelling next month. Above 0.20, a free week is offered.

**Made from:** logistic regression on the months named in `params.yaml`. Each version's record in `versions/`
holds the fingerprint of every file it learnt from.

**Scores:** AUC 0.871 to 0.872 on October to December 2026, learnt from January to September.

**Known faults**
- A broken month in the data passes straight into the next version.
- It has never seen the `student` plan, which starts in May 2027.
- The score is about the past. The answer for a month arrives a month later.

**Not for:** deciding anything about a person beyond whether to offer a free week.
