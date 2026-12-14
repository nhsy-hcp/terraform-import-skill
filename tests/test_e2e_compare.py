import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import e2e_compare as c  # noqa: E402

RTB, ACL = "rtb-0123456789abcdef0", "acl-0123456789abcdef0"


def res(rtype, **values):
    return {"mode": "managed", "type": rtype, "values": values}


def state(*resources, module=False):
    root = {"resources": list(resources)}
    return {"values": {"root_module": {"child_modules": [root]} if module else root}}


FIXTURE = state(
    res("aws_vpc", id="vpc-1"),
    res("aws_route_table", id=RTB, route=[]),
    res("aws_route", id="r-1", route_table_id=RTB, destination_cidr_block="0.0.0.0/0"),
    res("aws_network_acl", id=ACL),
    res("aws_network_acl_rule", id="n-1", network_acl_id=ACL, egress=False, rule_number=100),
    res("aws_iam_role_policy_attachment", id="made-by-module", role="r", policy_arn="arn:p"),
    {"mode": "data", "type": "aws_region", "values": {"id": "eu-west-1"}},
    module=True,
)
IMPORTED = [
    res("aws_vpc", id="vpc-1"),
    res("aws_route_table", id=RTB, route=[{"cidr_block": "0.0.0.0/0", "ipv6_cidr_block": ""}]),
    res("aws_network_acl", id=ACL, ingress=[{"rule_no": 100}], egress=[]),
    res("aws_iam_role_policy_attachment", id="r/arn:p", role="r", policy_arn="arn:p"),
]


def test_inline_routes_and_rules_count_as_imported():
    assert c.compare(FIXTURE, state(*IMPORTED)) == ([], [])


def test_missing_inline_route_and_rule_direction():
    imported = [
        IMPORTED[0],
        res("aws_route_table", id=RTB, route=[]),
        res("aws_network_acl", id=ACL, ingress=[], egress=[{"rule_no": 100}]),
        IMPORTED[3],
    ]
    missing, extra = c.compare(FIXTURE, state(*imported))
    assert missing == [
        ("aws_network_acl_rule", f"{ACL} ingress 100"),
        ("aws_route", f"{RTB} 0.0.0.0/0"),
    ]
    assert extra == []


def test_wrong_type_is_missing_and_extra():
    fixture = state(res("aws_default_security_group", id="sg-1"))
    imported = state(res("aws_security_group", id="sg-1"))
    assert c.compare(fixture, imported) == (
        [("aws_default_security_group", "sg-1")],
        [("aws_security_group", "sg-1")],
    )


@pytest.mark.parametrize(("imported", "code"), [(IMPORTED, 0), (IMPORTED[1:], 1)])
def test_exit_code(tmp_path, capsys, imported, code):
    paths = [tmp_path / "a.json", tmp_path / "b.json"]
    for path, data in zip(paths, (FIXTURE, state(*imported)), strict=True):
        path.write_text(json.dumps(data))
    assert c.main([str(p) for p in paths]) == code
    assert ("missing: aws_vpc vpc-1" in capsys.readouterr().out) == bool(code)
