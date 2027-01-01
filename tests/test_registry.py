"""The registry must never lose a version or move `live` without a person and a reason."""
import shutil
from pathlib import Path

import pandas as pd
import pytest
from conftest import signed

from src.booth.registry import back, live, move, predict, record, register, register_churn, trace


@pytest.fixture
def toy(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ["a.bin", "b.bin"]:
        Path(name).write_text(name, encoding="utf-8")
        register("toy", "ira", f"kept {name}", [name])


def test_versions_are_numbered_and_kept(toy):
    assert [record("toy", n)["why"] for n in (1, 2)] == ["kept a.bin", "kept b.bin"]


def test_a_move_needs_a_person_and_a_reason(toy):
    with pytest.raises(ValueError, match="person and a reason"):
        move("toy", 1, "ira", " ", expected=None)
    assert live("toy") is None


def test_a_second_mover_with_an_old_view_is_refused(toy):
    move("toy", 1, "ira", "first", expected=None)
    with pytest.raises(ValueError, match="look again"):
        move("toy", 2, "daniel", "mine too", expected=None)
    assert live("toy") == 1


def test_back_returns_to_the_earlier_version(toy):
    move("toy", 1, "ira", "first", expected=None)
    move("toy", 2, "ira", "second", expected=1)
    back("toy", "daniel", "2 misbehaved")
    assert live("toy") == 1


def test_a_reason_may_hold_commas_and_quotes(toy):
    why = 'she said "go", so we went'
    move("toy", 1, "ira", why, expected=None)
    assert pd.read_csv("models/toy/moves.csv").why.tolist() == [why]
    with pytest.raises(ValueError, match="no earlier"):
        back("toy", "ira", "nothing came before")


def test_usher_is_registered_and_not_live():
    assert live("usher") is None
    with pytest.raises(ValueError, match="2 of 6"):
        move("usher", 1, "daniel", "the demo is on Monday", expected=None)


def test_a_prediction_leads_back_to_its_data(tmp_path, monkeypatch):
    for path in ["params.yaml", "src/booth/pipeline.py", "src/booth/features.py", "data/accepted"]:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if Path(path).is_dir() else shutil.copy)(path, target)
    monkeypatch.chdir(tmp_path)
    move("churn", signed(register_churn("ira", "test")), "ira", "test", expected=None)
    predict("2027-01")
    assert all(line.startswith("ok") for line in trace("2027-01", "V210001")[3:])
    with open("data/accepted/2026-03.csv", "a", encoding="utf-8") as f:
        f.write("\n")
    assert any(line.startswith("CHANGED") for line in trace("2027-01", "V210001"))


def test_a_swapped_model_file_is_not_loaded(toy):
    (Path("models/churn/versions")).mkdir(parents=True)
    Path("models/churn/m.joblib").write_bytes(b"first")
    version = register("churn", "ira", "test", ["models/churn/m.joblib"])
    move("churn", signed(version), "ira", "test", expected=None)
    Path("models/churn/m.joblib").write_bytes(b"swapped")
    with pytest.raises(ValueError, match="has changed"):
        predict("2027-01")
