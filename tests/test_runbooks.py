"""A runbook that names a command nobody has is worse than none. These checks need no data."""
import re
from pathlib import Path

PAGES = sorted(p for p in Path("runbooks").glob("*.md") if p.name != "README.md")
PARTS = ["## What it means", "## Look", "## Do", "## Call", "## Tried"]


def commands(path):
    """The indented lines that start one of our programs: (module, its first word)."""
    return re.findall(r"^    python -m src\.booth\.(\w+) (\S+)", path.read_text(encoding="utf-8"), re.M)


def test_every_page_has_the_same_five_parts():
    assert PAGES
    for page in PAGES:
        found = re.findall(r"^## .+$", page.read_text(encoding="utf-8"), re.M)
        assert found == PARTS, f"{page.name}: {found}"


def test_the_index_lists_every_page():
    index = Path("runbooks/README.md").read_text(encoding="utf-8")
    for page in PAGES:
        assert f"({page.name})" in index, page.name


def test_every_command_exists():
    for page in sorted(Path("runbooks").glob("*.md")):
        for module, word in commands(page):
            source = Path(f"src/booth/{module}.py")
            assert source.exists(), f"{page.name}: no module {module}"
            if word.startswith("data/"):          # a file to check, not a sub-command
                continue
            assert f'"{word}"' in source.read_text(encoding="utf-8"), f"{page.name}: {module} has no {word}"


def test_every_action_has_a_name_and_a_day():
    for note in Path("reports/incidents").glob("*.md"):
        table = note.read_text(encoding="utf-8").split("## What we change")[1]
        rows = [line.split("|")[1:-1] for line in table.splitlines() if line.startswith("|")][2:]
        assert rows, note.name
        for action, who, by, state in rows:
            assert who.strip() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", by.strip()), f"{note.name}: {action}"
