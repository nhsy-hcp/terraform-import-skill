"""The PreToolUse guard that blocks destroying Terraform commands."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "skills/terraform-import/scripts"))
import guard_destroy as g  # noqa: E402

GUARD = Path(g.__file__)


def decide(command, cwd="/tmp"):
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
    proc = subprocess.run(
        [sys.executable, str(GUARD)], input=json.dumps(event), capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    if not proc.stdout:
        return None
    return json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize(
    "command",
    [
        "terraform destroy",
        "terraform -chdir=infra destroy -auto-approve",
        "tofu destroy",
        "terragrunt destroy",
        "/usr/local/bin/terraform destroy",
        "TF_LOG=debug terraform destroy",
        "cd infra && terraform destroy -auto-approve",
        "terraform init && terraform apply -destroy -auto-approve",
        "terraform apply -auto-approve",
        "terraform -chdir=infra apply",
        "terraform apply -replace=aws_instance.web",
        'bash -c "terraform destroy -auto-approve"',
        "sh -c 'cd infra; terraform apply -auto-approve'",
        'eval "terraform destroy"',
        "echo $(terraform destroy -auto-approve)",
        "sudo terraform destroy",
        'terraform destroy "unterminated',
    ],
)
def test_destroying_commands_are_denied(command):
    assert decide(command) is not None


@pytest.mark.parametrize(
    "command",
    [
        "terraform plan -destroy",
        "terraform -chdir=infra plan -out=.tmp/import.tfplan",
        "terraform validate -json > .tmp/validate.json",
        "terraform show -json | python3 -m tfimport.gen_imports mapped.json --state-json -",
        "terraform fmt -recursive",
        "terraform state list",
        "grep -n destroy README.md",
        "ls",
    ],
)
def test_other_commands_pass(command):
    assert decide(command) is None


def fake_show(monkeypatch, stdout, returncode=0):
    calls = []

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs.get("cwd")))
        return subprocess.CompletedProcess(cmd, returncode, stdout, "")

    monkeypatch.setattr(g.subprocess, "run", run)
    return calls


def plan_json(*actions):
    changes = [
        {"address": f"aws_s3_bucket.b{i}", "change": {"actions": a}} for i, a in enumerate(actions)
    ]
    return json.dumps({"format_version": "1.2", "resource_changes": changes})


def test_saved_plan_with_only_imports_is_allowed(monkeypatch, tmp_path):
    calls = fake_show(monkeypatch, plan_json(["no-op"], ["no-op"]))
    assert g.check("terraform -chdir=infra apply .tmp/import.tfplan", tmp_path) is None
    assert calls == [
        (["terraform", "-chdir=infra", "show", "-json", ".tmp/import.tfplan"], tmp_path)
    ]


@pytest.mark.parametrize("actions", [["delete"], ["delete", "create"], ["create", "delete"]])
def test_saved_plan_with_delete_or_replace_is_denied(monkeypatch, tmp_path, actions):
    fake_show(monkeypatch, plan_json(["no-op"], actions))
    reason = g.check("terraform apply .tmp/import.tfplan", tmp_path)
    assert reason and "aws_s3_bucket.b1" in reason


def test_unreadable_plan_is_denied(monkeypatch, tmp_path):
    fake_show(monkeypatch, "", returncode=1)
    assert "could not read saved plan" in g.check("terraform apply missing.tfplan", tmp_path)


def test_cd_is_followed_for_the_plan_check(monkeypatch, tmp_path):
    (tmp_path / "infra").mkdir()
    calls = fake_show(monkeypatch, plan_json(["no-op"]))
    g.check("cd infra && terraform apply plan.tfplan", tmp_path)
    assert calls[0][1] == tmp_path / "infra"


def test_non_bash_tools_are_ignored():
    proc = subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps({"tool_name": "Write", "tool_input": {"content": "terraform destroy"}}),
        capture_output=True,
        text=True,
    )
    assert proc.stdout == ""


def change(address, actions, importing=None, mode="managed"):
    body = {"actions": actions, **({"importing": {"id": importing}} if importing else {})}
    return {"address": address, "mode": mode, "change": body}


@pytest.mark.parametrize(
    ("changes", "denied"),
    [
        ([change("aws_vpc.a", ["no-op"], "vpc-1"), change("aws_vpc.b", ["create"])], True),
        ([change("aws_vpc.a", ["update"], "vpc-1"), change("aws_vpc.b", ["create"])], True),
        ([change("aws_vpc.a", ["no-op"], "vpc-1"), change("aws_vpc.b", ["update"])], False),
        # ordinary work, no import involved
        ([change("aws_vpc.a", ["no-op"]), change("aws_vpc.b", ["create"])], False),
        (
            [change("aws_vpc.a", ["no-op"], "vpc-1"), change("data.x.y", ["read"], None, "data")],
            False,
        ),
    ],
)
def test_saved_plan_that_imports_and_creates_is_denied(monkeypatch, tmp_path, changes, denied):
    fake_show(monkeypatch, json.dumps({"format_version": "1.2", "resource_changes": changes}))
    reason = g.check("terraform apply import.tfplan", tmp_path)
    assert bool(reason) is denied
    if denied:
        assert "also creates aws_vpc.b" in reason
