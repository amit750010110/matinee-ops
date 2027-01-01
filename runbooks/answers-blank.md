# Answers are blank

## What it means

Answers come back with no chance in them. The night watch says it like this, with a number in front:

> page answers ... answers have a blank or impossible score

When the switch is on `rule` or `none`, a blank chance is by design, and the watch leaves those answers out.

## Look

    python -m src.booth.router status
    python -m src.booth.watch night 2027-07 2027-07-31
    python -m src.booth.checks data/accepted/2027-07.csv

Give the watch the month being served, then today's date.

## Do

Switch on `model` and still blank: treat the input as broken, and send nothing.

    python -m src.booth.router switch none daniel "blank answers"

## Call

Daniel first, then Ira.

## Tried

Last tried on a practice clone, 12 February 2027, by Daniel (the date belongs to the story).
