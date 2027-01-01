"""The next person's test: every command in the runbooks, in order, on a throwaway copy."""
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ORDER = ["README.md", "too-many-offers.md", "file-stopped.md", "answers-blank.md"]
ROOT = Path.cwd()


def test_the_runbooks_run_as_written(tmp_path):
    for name in ("data", "params.yaml", "src", "runbooks", "reports"):
        source = ROOT / name
        (shutil.copytree if source.is_dir() else shutil.copy)(source, tmp_path / name)
    ran = 0
    for page in ORDER:
        for line in (tmp_path / "runbooks" / page).read_text(encoding="utf-8").splitlines():
            if not line.startswith("    python -m src.booth."):
                continue
            words = shlex.split(line)[1:]
            done = subprocess.run([sys.executable, *words], cwd=tmp_path, capture_output=True, text=True, timeout=120)
            said = done.stdout + done.stderr
            assert "Traceback" not in said and "refused:" not in said, f"{page}: {line.strip()}\n{said}"
            ran += 1
    assert ran >= 12
