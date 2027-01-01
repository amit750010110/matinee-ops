"""Every release starts small, the same viewer stays on the same side, and the way back is checked."""
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from conftest import signed

from src.booth import registry, router

ROOT = Path.cwd()
JUNE = pd.read_csv(ROOT / "data/accepted/2027-06.csv")


@pytest.fixture
def booth(tmp_path, monkeypatch):
    """A throwaway copy of the project, with version 1 live and a challenger in shadow."""
    for name in ("data", "params.yaml", "src"):
        source = ROOT / name
        (shutil.copytree if source.is_dir() else shutil.copy)(source, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models/churn").mkdir(parents=True)
    monkeypatch.setattr(router.gate, "main", lambda args: 0)      # the gate has its own tests, and takes seconds
    router.switch("model", "test", "setting up")
    registry.move("churn", signed(registry.register_churn("ira", "first")), "ira", "first", expected=None)
    signed(router.start("2027-03", "2027-05", "2027-06", "ira", "newer months"))
    return tmp_path


def test_a_viewer_keeps_their_side_as_the_share_grows():
    sides = [set(JUNE.viewer[JUNE.viewer.map(router.bucket) < share]) for share in router.STEPS]
    assert all(small <= big for small, big in zip(sides, sides[1:]))
    assert len(sides[0]) == 0 and len(sides[-1]) == len(JUNE)


def test_a_shadow_offers_nothing(booth):
    out = router.answer(JUNE)
    assert set(out["by"]) == {"1"} and out.attrs["differ"] > 0


def test_every_release_starts_at_one_per_cent(booth):
    assert router.step("ira", "quiet so far", expected=0) == 1


def test_two_routers_cannot_both_step(booth):
    router.step("ira", "go", expected=0)
    with pytest.raises(ValueError):
        router.step("daniel", "go", expected=0)
    (booth / "models/churn/router.lock").write_text("")
    with pytest.raises(ValueError):
        router.step("daniel", "go", expected=1)


def test_too_few_viewers_is_not_ok(booth):
    router.step("ira", "go", expected=0)
    assert router.watch(JUNE)[1].startswith("wait")
    assert router.judge(router.answer(JUNE.iloc[:0]), router.state())[0] == "wait"


def test_harm_to_everyone_stops_even_a_tiny_canary(booth):
    router.step("ira", "go", expected=0)
    out = router.answer(JUNE)
    assert router.judge(out.assign(offer=out.index % 3 == 0), router.state())[0] == "stop"


def test_one_challenger_at_a_time_and_only_after_a_yes(booth, monkeypatch):
    with pytest.raises(ValueError, match="still out"):
        router.start("2027-03", "2027-05", "2027-06", "daniel", "mine too")
    router.stop("ira", "make room", JUNE.head(200))
    monkeypatch.setattr(router.gate, "main", lambda args: 1)
    with pytest.raises(ValueError, match="gate"):
        router.start("2027-03", "2027-05", "2027-06", "daniel", "the gate said no")
    assert router.state()["challenger"] is None


def test_going_back_twice_does_not_bring_the_bad_one_back(booth):
    for share in router.STEPS[:-1]:
        router.step("ira", "go", expected=share)
    assert router.stop("daniel", "too many offers", JUNE.head(200)) == "rollback complete"
    with pytest.raises(ValueError, match="already went back"):
        router.stop("daniel", "pressed again", JUNE.head(200))
    assert registry.live("churn") == 1


def test_a_stop_says_so_when_the_switch_is_off_the_model(booth):
    router.switch("rule", "daniel", "offers look wrong")
    assert router.stop("daniel", "and the challenger too", JUNE.head(200)).endswith("no model answers")


def test_a_challenger_that_always_fails_is_stopped_and_nobody_sees_it(booth):
    router.step("ira", "go", expected=0)
    next(Path("models/churn").glob("versions/2.json")).write_text(
        json.dumps({**registry.record("churn", 2), "files": {"models/churn/gone.joblib": "0"}}))
    out, words = router.watch(JUNE)
    assert words.startswith("stop") and "rollback complete" in words
    assert set(out["by"]) == {"1"} and router.state()["challenger"] is None


def test_the_way_back_says_so_when_the_old_file_is_gone(booth):
    for share in router.STEPS[:-1]:
        router.step("ira", "go", expected=share)
    assert registry.live("churn") == 2
    for path in registry.record("churn", 1)["files"]:
        Path(path).unlink()
    assert router.stop("daniel", "too many offers", JUNE.head(200)).startswith("NOT rolled back")
    assert router.mode() == "rule" and registry.live("churn") == 2


def test_a_damaged_or_missing_switch_means_the_rule(booth):
    for text in ("{", "{}", '{"mode": "turbo"}'):
        Path("models/churn/switch.json").write_text(text)
        assert router.mode() == "rule"
    Path("models/churn/switch.json").unlink()
    assert set(router.answer(JUNE)["by"]) == {"rule"}

def test_a_waiver_is_passed_to_the_gate(booth, monkeypatch):
    router.stop("ira", "clear the shadow", JUNE.head(10))
    seen = []
    monkeypatch.setattr(router.gate, "main", lambda args: seen.append(args) or 1)
    with pytest.raises(ValueError, match="no yes from the gate"):
        router.start("2027-03", "2027-05", "2027-06", "ira", "why", waiver=("groups", "daniel", "looked"))
    assert seen[0][4:] == ["waive", "groups", "daniel", "looked"]
