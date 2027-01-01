"""Start a round every so often, with nobody typing.

    python -m prefect server start          in one window (no account)
    python -m src.booth.schedule 86400      in another: a round a day, until this process is stopped

It runs only while this computer is on and both windows are open. `python -m src.booth.watch alive`, run from another
machine, is how you find out that it stopped. Needs: python -m pip install prefect==3.9.9
"""
import sys

from prefect import flow

from src.booth.nightly import one_round


@flow(name="booth-round", log_prints=True)
def booth_round():
    one_round("schedule")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) < 60:
        sys.exit("say how many seconds between rounds, 60 or more")
    booth_round.serve(name="watching", interval=int(sys.argv[1]), limit=1)
