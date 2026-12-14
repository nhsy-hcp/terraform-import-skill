"""The match rounds against real Terraform: no provider download, no cloud, no credentials.

`terraform_data` has nothing live to match, so every ID is given with --match. This proves
the mechanics: unknown values, failed plans, module and for_each addresses, the hook.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from tfimport import match as m

sys.path.insert(0, str(Path(__file__).parent.parent / "skills/terraform-import/scripts"))
import guard_destroy  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("terraform"), reason="needs terraform")

MAIN = """
resource "terraform_data" "vpc" {
}

module "net" {
  source = "./net"
  vpc_id = terraform_data.vpc.id
}
"""
# for_each over an ID that is unknown until the parent is imported: the first plan fails
NET = """
variable "vpc_id" {
  type = string
}

resource "terraform_data" "subnet" {
  for_each = toset(["${var.vpc_id}]a", "${var.vpc_id}.b"])
}
"""


@pytest.fixture
def project(tmp_path, capsys):
    (tmp_path / "net").mkdir()
    (tmp_path / "main.tf").write_text(MAIN)
    (tmp_path / "net/main.tf").write_text(NET)
    (tmp_path / "mapped.json").write_text('{"mapped": []}')

    def terraform(*args, check=True):
        cmd = ["terraform", *args]
        proc = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True, check=False)
        assert not check or proc.returncode == 0, proc.stderr
        return proc

    def match(*flags):
        terraform("plan", "-input=false", "-out=match.tfplan", check=False)
        (tmp_path / "plan.json").write_text(terraform("show", "-json", "match.tfplan").stdout)
        base = [str(tmp_path / "mapped.json"), "--plan-json", str(tmp_path / "plan.json")]
        base += ["--dir", str(tmp_path), "--decisions", str(tmp_path / "state.json")]
        out = ["-o", str(tmp_path / "report.json")]
        m.main([*base, *out, *flags])
        report = json.loads((tmp_path / "report.json").read_text())
        if report["approval"]:
            m.main([*base, "--write", report["approval"]])
        capsys.readouterr()
        return report

    terraform("init", "-input=false")
    return terraform, match, tmp_path


def test_rounds_import_everything_to_its_own_address(project):
    terraform, match, path = project
    first = match()
    assert first["plan_failed"] and first["stuck"]
    assert [e["address"] for e in first["unsupported"]] == ["terraform_data.vpc"]

    match("--match", "terraform_data.vpc=v1")
    second = match()
    subnets = [e["address"] for e in second["unsupported"]]
    assert subnets == [
        'module.net.terraform_data.subnet["v1.b"]',
        'module.net.terraform_data.subnet["v1]a"]',
    ]
    assert not second["plan_failed"] and not second["finished"]

    # one subnet imported, one not: applying now would create it, and the hook says no
    match("--match", f"{subnets[0]}=s1")
    terraform("plan", "-input=false", "-out=import.tfplan")
    reason = guard_destroy.check("terraform apply import.tfplan", path)
    assert reason and subnets[1] in reason

    match("--match", f"{subnets[1]}=s2")
    last = match()
    assert last["finished"], last
    terraform("plan", "-input=false", "-out=import.tfplan")
    assert guard_destroy.check("terraform apply import.tfplan", path) is None
    terraform("apply", "-input=false", "import.tfplan")
    state = json.loads(terraform("show", "-json").stdout)["values"]["root_module"]
    resources = state["resources"] + state["child_modules"][0]["resources"]
    assert {r["address"]: r["values"]["id"] for r in resources} == {
        "terraform_data.vpc": "v1",
        subnets[0]: "s1",
        subnets[1]: "s2",
    }
    terraform("plan", "-input=false", "-detailed-exitcode")  # exit 0: nothing left to do
