"""Structure checks for the claude plugin eval suite (free; the evals themselves are not run)."""

import re
from pathlib import Path

import pytest

EVALS = Path(__file__).parent.parent / "evals"
CASES = sorted(p for p in EVALS.iterdir() if (p / "prompt.md").exists())
FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n", re.S)


def frontmatter(path):
    m = FRONTMATTER.match(path.read_text())
    assert m, f"{path} has no frontmatter"
    return m.group(1)


def test_suite_has_cases():
    assert len(CASES) >= 6


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_case_structure(case):
    meta = frontmatter(case / "prompt.md")
    assert "offline" in meta and "allowed_tools:" in meta and "max_turns:" in meta
    # offline cases never get a shell: they must not reach a cloud
    assert "Bash" not in meta
    graders = sorted((case / "graders").glob("*.md"))
    assert graders, "case has no graders"
    for grader in graders:
        assert re.search(r"^type: (llm|regex|tool_used)$", frontmatter(grader), re.M), grader


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_scaffold_points_at_existing_fixture(case):
    scaffold = case / "scaffold.sh"
    if not scaffold.exists():
        assert not (case / "case.yaml").exists()
        return
    assert "scaffold_script: scaffold.sh" in (case / "case.yaml").read_text()
    fixture = re.search(r"stage\.sh\" (\S+)", scaffold.read_text()).group(1)
    assert (EVALS / "fixtures" / fixture).is_dir()
