"""Who may release, what the trail shows, which columns are never read, and who owns each model."""
import json
from pathlib import Path

import pytest

from src.booth import registry, trail
from src.booth.gate import house_rules
from src.booth.pipeline import CAT, NUM

ROOT = Path.cwd()


@pytest.fixture
def two(tmp_path, monkeypatch):
    """Two churn versions that ira registered, in an empty folder."""
    monkeypatch.chdir(tmp_path)
    for name in ["a.bin", "b.bin"]:
        Path(name).write_text(name, encoding="utf-8")
        registry.register("churn", "ira", f"kept {name}", [name])


def test_the_columns_obey_the_house_rules():          # a forbidden column fails every build, with no data needed
    assert house_rules(NUM + CAT) == []


def test_a_forbidden_column_is_named():
    assert house_rules(["fee", "household"]) == ["household: it names a home"]


def test_who_registered_it_cannot_approve_it(two):
    with pytest.raises(ValueError, match="second person"):
        registry.approve("churn", 1, " IRA ", "looks fine", "trust me")


def test_no_approval_no_first_move(two):
    with pytest.raises(ValueError, match="no second person"):
        registry.move("churn", 1, "ira", "looks fine", expected=None)
    assert registry.live("churn") is None


def test_no_gate_answer_needs_a_written_reason(two):
    with pytest.raises(ValueError, match="gate has no yes"):
        registry.approve("churn", 1, "daniel", "looks fine")


def test_a_changed_record_loses_its_approval(two):
    registry.approve("churn", 1, "daniel", "read it", "first version")
    path = Path("models/churn/versions/1.json")
    path.write_text(path.read_text(encoding="utf-8").replace("kept a.bin", "other"), encoding="utf-8")
    with pytest.raises(ValueError, match="no second person"):
        registry.move("churn", 1, "ira", "go", expected=None)


def test_the_way_back_needs_one_person(two):
    for n in (1, 2):
        registry.approve("churn", n, "daniel", "read it", "no gate in a test")
        registry.move("churn", n, "ira", "go", expected=registry.live("churn"))
    registry.back("churn", "ira", "2 misbehaved, at night, alone")
    assert registry.live("churn") == 1
    assert trail.verify()[0]


def test_a_quiet_edit_is_found(tmp_path):
    log = tmp_path / "trail.jsonl"
    for who in ["ira", "daniel", "ira"]:
        kept = trail.add(who, "approved churn 2", "gate passed", log=log, when="2027-06-01 10:00")
    assert trail.verify(kept, log)[0]
    log.write_text(log.read_text(encoding="utf-8").replace('"daniel"', '"ira"'), encoding="utf-8")
    ok, words = trail.verify(kept, log)
    assert not ok and "line 2" in words


def test_a_rewritten_trail_fails_against_a_kept_mark(tmp_path):
    log = tmp_path / "trail.jsonl"
    kept = trail.add("daniel", "approved churn 2", "gate passed", log=log, when="2027-06-01 10:00")
    log.unlink()
    trail.add("ira", "approved churn 2", "gate passed", log=log, when="2027-06-01 10:00")
    assert trail.verify(None, log)[0]                     # the new chain fits itself
    assert not trail.verify(kept, log)[0]


def test_every_model_has_an_owner_and_a_second():
    report = (ROOT / "reports/audit.md").read_text(encoding="utf-8")
    rows = [line.split("|") for line in report.split("## Owners")[1].split("##")[0].splitlines() if line.startswith("|")]
    named = {cells[1].strip(): (cells[2].strip(), cells[3].strip()) for cells in rows[2:]}
    for folder in [p for p in (ROOT / "models").iterdir() if p.is_dir()]:
        owner, second = named.get(folder.name, ("", ""))
        assert owner and second and owner != second, f"models/{folder.name} needs an owner and a second in reports/audit.md"
