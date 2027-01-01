# Far too many offers

## What it means

More than 20 viewers in 100 are offered a free week, or the router has stopped a release by itself.
A model, its input or the world has changed. Nothing here says which.

## Look

Change the month in every line to the one being scored.

    python -m src.booth.router status
    python -m src.booth.checks data/accepted/2027-07.csv

`status` names the live version and any challenger. `stop` from the checks means the file is the problem.

## Do

If the checks say stop, send nothing until the file is right:

    python -m src.booth.router switch none daniel "the file is broken"

If the file is fine and a new version went out, go back:

    python -m src.booth.router stop daniel "too many offers"

Then count again, whatever the last line said:

    python -m src.booth.router answer 2027-07

`rollback complete` means the old version answers. It does not mean the offers are normal again. On July's broken
file, going back took the offers up, from 438 to 543.

## Call

Ira, who trains the model. Moving the switch back to `model` needs her yes.

## Tried

Last tried on a practice clone, 12 February 2027, by Daniel (the date belongs to the story).
