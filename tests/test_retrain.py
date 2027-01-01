"""When to train, on what, and when to stop and call somebody."""
import shutil
from pathlib import Path

import pandas as pd
import pytest
from conftest import signed

from src.booth import pipeline, registry, retrain, router

ROOT = Path.cwd()


@pytest.fixture
def booth(tmp_path, monkeypatch):
    """A throwaway copy with version 1 live, trained on January to November 2026."""
    for name in ("data", "params.yaml", "src"):
        source = ROOT / name
        (shutil.copytree if source.is_dir() else shutil.copy)(source, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models/churn").mkdir(parents=True)
    monkeypatch.setattr(router.gate, "main", lambda args: 0)      # the gate has its own tests, and takes seconds
    registry.move("churn", signed(registry.register_churn("ira", "first")), "ira", "first", expected=None)
    return tmp_path


def run(today):
    return retrain.run(today, "ira", "monthly")


def last_result():
    return retrain.history().result.iloc[-1]


def test_answers_that_are_not_in_yet_are_not_used(booth):
    assert retrain.usable("2027-06-01")[-1] == "2027-04"      # half of May arrives on 11 June
    assert retrain.usable("2027-06-11")[-1] == "2027-05"


def test_a_yes_goes_to_shadow_and_never_live(booth):
    run("2027-04-01")
    assert last_result() == "shadow"
    assert router.state() == {"challenger": 2, "share": 0} and registry.live("churn") == 1


def test_nothing_new_and_a_challenger_still_out(booth):
    run("2027-04-01")
    run("2027-05-01")
    assert last_result() == "wait"
    router.stop("ira", "make room", retrain.month_rows("2027-03").head(200))
    run("2027-04-02")
    assert last_result() == "nothing"


def test_params_can_name_a_month_of_2027(booth):
    assert pipeline.months("2027-01", "2027-02").cancelled.notna().all()


def test_a_month_without_answers_is_refused_in_plain_words(booth):
    path = Path("data/labels/2027-02.csv")
    pd.read_csv(path).head(100).to_csv(path, index=False)
    with pytest.raises(ValueError, match="no answer yet"):
        pipeline.months("2027-01", "2027-02")
    path.unlink()
    with pytest.raises(ValueError, match="no answers yet"):
        pipeline.months("2027-01", "2027-02")


def test_a_broken_month_needs_a_person(booth):
    assert run("2027-09-01") == 3
    assert "2027-07" in retrain.history().words.iloc[-1]
    Path("never_learn.csv").write_text("month,who,why\n2027-07,ira,broken export\n")
    run("2027-09-01")
    assert last_result() == "shadow"
    assert "2027-07" not in retrain.learnt_months(2)


def test_three_noes_call_a_person(booth, monkeypatch):
    monkeypatch.setattr(router.gate, "main", lambda args: 1)
    assert [run(day) for day in ("2027-02-01", "2027-03-01", "2027-04-01")] == [2, 2, 3]


def test_training_that_dies_is_not_a_no(booth, monkeypatch):
    def dies(rows, C):
        raise MemoryError("out of memory")
    monkeypatch.setattr(router, "train", dies)
    assert run("2027-04-01") == 1 and last_result() == "failed"
    assert router.state()["challenger"] is None and not Path("models/churn/retrain.lock").exists()


def test_two_retrains_at_once(booth):
    Path("models/churn/retrain.lock").write_text("")
    with pytest.raises(ValueError, match="another retrain"):
        run("2027-04-01")


def test_the_age_limit_speaks(booth, capsys):
    assert run("2027-06-01") == 3
    assert "TOO OLD" in capsys.readouterr().out


def test_the_gate_compares_with_what_is_live(booth):
    run("2027-04-01")
    signed(2)                                            # the second person, before the last step
    for share in router.STEPS[:-1]:
        router.step("ira", "fine", expected=share)
    assert registry.live("churn") == 2
    run("2027-05-01")
    assert retrain.read_params()["train_to"] == retrain.learnt_months(2)[-1]
