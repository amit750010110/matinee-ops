"""Which tests need Matinee's data. `-m "not data"` leaves them out where there is none."""
import pytest

NEEDS_DATA = {"test_behaviour.py", "test_checks.py", "test_gate.py", "test_pipeline.py", "test_serve.py",
              "test_router.py", "test_watch.py",
              "test_retrain.py",
              "test_runbooks_run.py",
              "test_a_prediction_leads_back_to_its_data", "test_both_agree_on_the_real_events"}


@pytest.fixture(scope="session", autouse=True)
def a_trail_of_our_own(tmp_path_factory):
    """Tests approve and move pretend models: none of that belongs in the project's real trail."""
    from src.booth import trail
    real, trail.LOG = trail.LOG, tmp_path_factory.mktemp("trail") / "trail.jsonl"
    yield
    trail.LOG = real


def pytest_configure(config):
    config.addinivalue_line("markers", "data: reads data/accepted, which is not in Git")


def pytest_ignore_collect(collection_path, config):
    # these files read data as they are imported, so leaving their tests out is too late
    wants_none = config.getoption("markexpr") == "not data"
    return True if wants_none and collection_path.name in NEEDS_DATA else None


def pytest_collection_modifyitems(items):
    for item in items:
        if item.path.name in NEEDS_DATA or item.originalname in NEEDS_DATA:
            item.add_marker(pytest.mark.data)


def signed(version, name="churn"):
    """A first move to live needs a second person. In a test no gate has run, so the reason is written."""
    from src.booth.registry import approve
    approve(name, version, "daniel", "a test", "a test: no gate was run")
    return version
