"""The launch check must not count what never happened."""
from src.booth import launch

CLAIMS = [{"test": test, "points": "1", "proof": "x"} for test in ("i2", "o2", "i7")]
GOOD = {"tests/test_checks.py", "tests/test_registry.py", "tests/test_watch.py", "tests/test_router.py"}


def words(github, rounds, good=GOOD):
    return [(test, counted, word) for test, _, counted, word, _ in launch.judge(CLAIMS, good, github, rounds)]


def test_without_a_github_run_or_a_schedule_the_second_half_is_only_promised():
    assert words(False, 0) == [("i2", 0.5, "promised"), ("o2", 0.5, "promised"), ("i7", 1.0, "shown")]


def test_with_both_it_is_shown():
    assert [word for *_, word in words(True, 12)] == ["shown"] * 3


def test_a_failing_proof_earns_nothing():
    assert words(True, 12, GOOD - {"tests/test_router.py"})[2] == ("i7", 0.0, "MISSING")


def test_a_test_with_no_proof_on_file_earns_nothing():
    assert launch.judge([{"test": "z9", "points": "1", "proof": "x"}], GOOD, True, 1)[0][2] == 0.0
