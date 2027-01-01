# The checks say stop

## What it means

A file that landed cannot be used as it is. It is in `data/quarantine/`, unchanged, with the reason beside it.
Nothing has been scored with it.

## Look

    python -m src.booth.checks data/incoming/2027-01-doubled.csv

Use the name of the file that stopped. Every file that ever landed has a line in `reports/checks.csv`.

## Do

Do not copy the file into `data/accepted/`, and do not repair it by hand. Send the reason to whoever makes the
export. When the new file lands, check it:

    python -m src.booth.checks data/incoming/2027-01.csv

## Call

The app team, who own the export. Ira, if they say the file is right and the rule is wrong.

## Tried

Last tried on a practice clone, 12 February 2027, by Daniel (the date belongs to the story).
