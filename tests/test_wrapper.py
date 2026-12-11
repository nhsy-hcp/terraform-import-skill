"""Smoke tests for scripts/tfimport.sh (PYTHONPATH wiring, usage)."""

import json
import subprocess
from pathlib import Path

WRAPPER = Path(__file__).parent.parent / "skills/terraform-import/scripts/tfimport.sh"


def run(*args, cwd=None):
    return subprocess.run(
        ["bash", str(WRAPPER), *args], capture_output=True, text=True, cwd=cwd, check=False
    )


def test_usage_without_module():
    proc = run()
    assert proc.returncode == 2 and "usage:" in proc.stderr


def test_runs_a_module_from_any_directory(tmp_path, fixtures):
    proc = run("discover", "gcp", "--input", str(fixtures / "gcp/assets.json"), cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert len(json.loads(proc.stdout)) == 9
