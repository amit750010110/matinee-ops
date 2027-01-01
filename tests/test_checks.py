"""The checks must stop the files that once hurt us, and must not stop a good one."""
import shutil
from pathlib import Path

import pandas as pd
import pytest

from src.booth.checks import check, take

LAST = pd.read_csv("data/accepted/2026-12.csv")


def answer(name):
    return check(pd.read_csv(f"data/incoming/2027-01{name}.csv"), LAST, "2027-01")


def test_the_good_file_goes_in():
    assert answer("")[0] == "accept"


@pytest.mark.parametrize("name", ["-empty", "-minutes", "-renamed", "-doubled", "-cut", "-dollars"])
def test_a_broken_file_stops(name):
    assert answer(name)[0] == "stop"


def test_one_bad_row_is_set_aside():
    word, _, good = answer("-onebad")
    assert (word, len(good)) == ("set aside", 1999)


def test_an_accepted_month_is_never_swapped(tmp_path, monkeypatch):
    files = [Path(f"data/incoming/2027-01{name}.csv").resolve() for name in ["", "", "-onebad"]]
    (tmp_path / "data/accepted").mkdir(parents=True)
    shutil.copy("data/accepted/2026-12.csv", tmp_path / "data/accepted")
    monkeypatch.chdir(tmp_path)
    assert [take(f)[0] for f in files] == ["accept", "accept", "stop"]      # the same file twice is harmless
    assert len(pd.read_csv("data/accepted/2027-01.csv")) == 2000
