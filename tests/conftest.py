"""Which tests need Matinee's data. `-m "not data"` leaves them out where there is none."""
import pytest

NEEDS_DATA = {"test_behaviour.py", "test_checks.py", "test_gate.py", "test_pipeline.py",
              "test_a_prediction_leads_back_to_its_data"}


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
