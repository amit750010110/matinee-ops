"""The whole way through on made-up rows: runs on every change, with no data and no secret."""
import shutil
from pathlib import Path

import pytest
from conftest import signed

from src.booth.pipeline import read_params, run
from src.booth.registry import move, predict, register_churn, trace
from tests.fake_data import month, write


@pytest.fixture
def small(tmp_path, monkeypatch):
    """A copy of the project's settings and code, with made-up months where the data would be."""
    for path in ["params.yaml", "src/booth/pipeline.py", "src/booth/features.py"]:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, tmp_path / path)
    write(tmp_path)
    monkeypatch.chdir(tmp_path)
    return read_params()


def test_the_made_up_rows_keep_the_awkward_ones():
    rows = month("2027-01")
    assert rows.age.isna().any() and rows.hours_watched.isna().any()
    assert (rows.age == 0).any() and (rows.hours_watched == 0).any()
    assert {"Premium Annual", "Student"} <= set(rows.plan)
    assert rows.viewer.str.match("V21").all() and 0 < rows.cancelled.mean() < 0.5


def test_training_twice_gives_one_fingerprint(small):
    first, second = (run(small, work=Path("data") / name) for name in "ab")
    assert all(second["steps"].values())                      # nothing was borrowed from the first run
    assert first["fingerprint"] == second["fingerprint"]


def test_from_a_file_to_an_offer_and_back(small):
    move("churn", signed(register_churn("ci", "small run")), "ci", "small run", expected=None)
    predict("2027-01")
    assert all(line.startswith("ok") for line in trace("2027-01", "V210001")[3:])
