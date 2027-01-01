"""Small checks for the pipeline: run with `python -m pytest -q`."""
import pytest

from src.booth.pipeline import read_params, run


def test_two_fresh_runs_give_one_fingerprint(tmp_path):
    params = read_params()
    first, second = (run(params, work=tmp_path / name) for name in "ab")
    assert all(second["steps"].values())                      # nothing was borrowed from the first run
    assert first["fingerprint"] == second["fingerprint"]


def test_a_typo_in_a_setting_stops_the_run(tmp_path):
    bad = tmp_path / "params.yaml"
    bad.write_text("thresold: 0.2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown setting"):
        read_params(bad)


def test_only_what_changed_runs_again(tmp_path):
    params = read_params()
    run(params, work=tmp_path)
    assert not any(run(params, work=tmp_path)["steps"].values())
    again = run({**params, "threshold": 0.3}, work=tmp_path)["steps"]
    assert [name for name, ran in again.items() if ran] == ["score"]


def test_a_half_written_file_is_made_again(tmp_path):
    params = read_params()
    whole = run(params, work=tmp_path)["fingerprint"]
    scores = tmp_path / "scores.csv"
    scores.write_bytes(scores.read_bytes()[:500])
    again = run(params, work=tmp_path)
    assert again["steps"]["score"] and again["fingerprint"] == whole


def test_a_second_run_waits_outside(tmp_path):
    (tmp_path / "lock").touch()
    with pytest.raises(RuntimeError, match="another run"):
        run(read_params(), work=tmp_path)


@pytest.mark.parametrize("change, wanted, words", [
    ({}, [], "no steps"),
    ({}, ["trian"], "unknown step"),
    ({"train_from": "2026-12"}, ["score"], "no months"),
    ({"test_month": "2027-13"}, ["score"], "no months"),
])
def test_nothing_to_do_is_not_success(tmp_path, change, wanted, words):
    with pytest.raises(ValueError, match=words):
        run({**read_params(), **change}, wanted, work=tmp_path)


def test_a_month_with_no_file_stops(tmp_path, monkeypatch):
    params = read_params()
    monkeypatch.chdir(tmp_path)                               # a project with no data in it
    with pytest.raises(FileNotFoundError, match="2026-01.csv is not there"):
        run(params, work=tmp_path / "work")
