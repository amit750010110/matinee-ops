# The Friday file

Written without blame. The people and the times are made up; the counts come from running the course's model.

## What happened

The app's export began sending watching time in minutes where it had sent hours. The column kept its name.
The churn model read everybody as a very heavy viewer, and the list of people to offer a free week came out short.

## Who it touched

- The list had 44 names instead of 212.
- It reached 17 of the 142 viewers who were about to leave. The right file reaches 76, so 59 were missed.
- Nobody was charged, and nobody got something they should not have.

## Time line

| when (made up) | what |
|---|---|
| Thu 4 Feb, 18:00 | the export is tidied; hours become minutes |
| Fri 5 Feb, 09:00 | the job runs, without an error, and writes 44 names |
| Fri 5 Feb, 09:10 | Ira reads the short list as good news |
| Mon 8 Mar, 10:00 | February's answers arrive: far more people left than were offered anything |
| Mon 8 Mar, 11:30 | the middle viewer is found to have "watched" 840 hours in a month of 744 |

## Causes

- The unit of a column changed, and the people who read the file were not told.
- Nothing checked a file before the model read it.
- Nobody compared the length of the list with last month's.
- A short list looked like good news, and good news is rarely questioned.

## What luck did

The mistake took offers away. The other way round, it would have sent free weeks to people who were staying.
We also kept the file: without it we could not have shown what happened.

## What we change

| action | who | by | state |
|---|---|---|---|
| refuse a file whose middle value moves threefold (src/booth/checks.py) | Ira | 2027-03-15 | done |
| compare the length of each list with last month's, and ask when it halves | Daniel | 2027-03-31 | open |
| agree units and notice of changes with the app team, in writing | Ira | 2027-03-31 | open |
