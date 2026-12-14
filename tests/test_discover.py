import json

import pytest
from tfimport import discover as d


def by_type(records):
    return {r["native_type"]: r for r in records}


def test_parse_arn_variants():
    assert d.parse_arn("arn:aws:s3:::bkt")["type"] == "bucket"
    assert d.parse_arn("arn:aws:rds:r:1:db:orders")["id"] == "orders"
    assert d.parse_arn("arn:aws:iam::1:role/a/b")["id"] == "a/b"
    assert d.parse_arn("arn:aws:logs:r:1:log-group:/x/y:*")["id"] == "/x/y"
    assert d.parse_arn("arn:aws:sns:r:1:topic-a")["type"] == "topic"
    assert d.parse_arn("arn:aws:sns:r:1:topic-a:abc")["type"] == "subscription"
    with pytest.raises(ValueError):
        d.parse_arn("vpc-123")


def test_parse_aws_tagging(fixtures):
    recs = by_type(d.parse_aws(json.loads((fixtures / "aws/tagging.json").read_text())))
    vpc = recs["ec2:vpc"]
    assert vpc["id"] == "vpc-0abc1234"
    assert vpc["name"] == "main-vpc"
    assert vpc["region"] == "eu-west-1"
    assert vpc["tags"]["env"] == "prod"
    assert vpc["attributes"]["account"] == "123456789012"
    assert recs["iam:role"]["attributes"]["leaf"] == "app-role"
    assert recs["iam:role"]["name"] == "app-role"
    assert recs["s3:bucket"]["id"] == "example-logs-bucket"
    assert recs["sqs:queue"]["id"] == "jobs-queue"
    assert recs["elasticloadbalancing:loadbalancer"]["id"].startswith("app/web-alb/")
    # regression: ELB names came out as the ARN hash
    assert recs["elasticloadbalancing:loadbalancer"]["name"] == "web-alb"


def test_parse_aws_resource_explorer(fixtures):
    data = json.loads((fixtures / "aws/resource_explorer.json").read_text())
    [rec] = d.parse_aws(data)
    assert rec["native_type"] == "lambda:function"
    assert rec["tags"] == {"team": "core"}


def test_parse_gcp(fixtures):
    recs = by_type(d.parse_gcp(json.loads((fixtures / "gcp/assets.json").read_text())))
    inst = recs["compute.googleapis.com/Instance"]
    assert inst["id"] == "projects/demo-proj/zones/europe-west1-b/instances/vm-1"
    assert inst["attributes"]["project"] == "demo-proj"
    assert inst["tags"] == {"env": "dev"}
    assert recs["storage.googleapis.com/Bucket"]["id"] == "demo-assets-bucket"


def test_parse_azure_graph_normalizes_ids(fixtures):
    recs = by_type(d.parse_azure(json.loads((fixtures / "azure/graph.json").read_text())))
    vnet = recs["microsoft.network/virtualnetworks"]
    assert "/resourceGroups/rg-app/" in vnet["id"]
    assert vnet["tags"] == {}
    assert recs["microsoft.compute/virtualmachines"]["attributes"]["os_type"] == "Linux"


def test_parse_azure_resource_list_lowercases_type(fixtures):
    data = json.loads((fixtures / "azure/resource_list.json").read_text())
    [rec] = d.parse_azure(data)
    assert rec["native_type"] == "microsoft.keyvault/vaults"


def test_parse_generic_csv_and_json(fixtures):
    recs = d.parse_generic((fixtures / "generic.csv").read_text())
    assert recs[0]["native_type"] == "cloudflare_zone"
    assert recs[1]["name"] == "my-repo"
    recs = d.parse_generic('[{"tf_type": "x_y", "import_id": "a/b"}]')
    assert recs[0]["name"] == "b"


def test_commands_are_read_only():
    aws = d.aws_command("eu-west-1", ["env=prod", "team"], "tagging", None)
    assert aws[:3] == ["aws", "resourcegroupstaggingapi", "get-resources"]
    assert "Key=env,Values=prod" in aws and "Key=team" in aws
    assert d.aws_command(None, [], "resource-explorer", "service:ec2")[1] == "resource-explorer-2"
    gcp = d.gcp_command("projects/p", ["compute.googleapis.com/Instance"], None)
    assert gcp[:3] == ["gcloud", "asset", "search-all-resources"]
    az = d.azure_command("sub", "rg-app", "graph")
    assert az[:3] == ["az", "graph", "query"]
    assert "resourceGroup =~ 'rg-app'" in az[4]
    assert d.azure_command(None, "rg", "resource-list")[:3] == ["az", "resource", "list"]


def test_main_uses_runner_and_writes_output(tmp_path, fixtures):
    calls = []

    def fake_runner(cmd):
        calls.append(cmd)
        return (fixtures / "aws/tagging.json").read_text()

    out = tmp_path / "inv.json"
    assert d.main(["aws", "--region", "eu-west-1", "-o", str(out)], runner=fake_runner) == 0
    assert calls and calls[0][0] == "aws"
    assert len(json.loads(out.read_text())) == 10


def test_main_input_skips_cli(tmp_path, fixtures):
    def boom(cmd):
        raise AssertionError("CLI must not run with --input")

    out = tmp_path / "inv.json"
    d.main(["gcp", "--input", str(fixtures / "gcp/assets.json"), "-o", str(out)], runner=boom)
    assert len(json.loads(out.read_text())) == 9


def test_gcp_requires_scope():
    with pytest.raises(SystemExit):
        d.main(["gcp"], runner=lambda c: "[]")


# --- regressions from review -------------------------------------------------


def test_repeated_tags_use_one_tag_filters_flag():
    # The AWS CLI keeps only the last --tag-filters flag, which widened the scope.
    cmd = d.aws_command(None, ["env=prod", "team=a", "env=stage", "owner"], "tagging", None)
    assert cmd.count("--tag-filters") == 1
    i = cmd.index("--tag-filters")
    assert cmd[i + 1 : i + 4] == ["Key=env,Values=prod,stage", "Key=team,Values=a", "Key=owner"]


def test_aws_subtypes_and_partition():
    def rec(arn):
        return d._aws_record(arn, {})

    assert rec("arn:aws:elasticloadbalancing:r:1:loadbalancer/old-elb")["native_type"] == (
        "elasticloadbalancing:loadbalancer/classic"
    )
    assert rec("arn:aws:lambda:r:1:function:f:1")["native_type"] == "lambda:function-version"
    stream = rec("arn:aws:dynamodb:r:1:table/t/stream/2026-01-01T00:00:00.000")
    assert stream["native_type"] == "dynamodb:table/stream"
    assert rec("arn:aws-cn:sqs:cn-north-1:1:q")["attributes"]["domain"] == "amazonaws.com.cn"


def test_gcp_cluster_zone_becomes_location_and_sa_email(fixtures):
    recs = by_type(d.parse_gcp(json.loads((fixtures / "gcp/assets.json").read_text())))
    assert recs["container.googleapis.com/Cluster"]["id"] == (
        "projects/demo-proj/locations/europe-west1-b/clusters/gke-1"
    )
    sas = [
        r
        for r in d.parse_gcp(json.loads((fixtures / "gcp/assets.json").read_text()))
        if r["native_type"] == "iam.googleapis.com/ServiceAccount"
    ]
    assert {r["attributes"]["email"] for r in sas} == {
        "app@demo-proj.iam.gserviceaccount.com",
        "ci@demo-proj.iam.gserviceaccount.com",
    }


def test_azure_graph_follows_skip_token():
    pages = {
        None: {
            "data": [
                {
                    "id": "/subscriptions/s/resourceGroups/a",
                    "name": "a",
                    "type": "microsoft.resources/subscriptions/resourcegroups",
                }
            ],
            "skip_token": "t1",
        },
        "t1": {
            "data": [
                {
                    "id": "/subscriptions/s/resourceGroups/b",
                    "name": "b",
                    "type": "microsoft.resources/subscriptions/resourcegroups",
                }
            ]
        },
    }

    def runner(cmd):
        token = cmd[cmd.index("--skip-token") + 1] if "--skip-token" in cmd else None
        return json.dumps(pages[token])

    assert [r["name"] for r in d.discover(d.build_parser().parse_args(["azure"]), runner)] == [
        "a",
        "b",
    ]


def test_azure_rejects_unsafe_resource_group():
    with pytest.raises(SystemExit):
        d.azure_kql("rg' | project secrets")


def test_cli_failure_is_a_message_not_a_traceback():
    def failing(cmd):
        raise RuntimeError("command failed (255): aws ...\nExpiredToken")

    with pytest.raises(SystemExit, match="discovery failed: command failed"):
        d.main(["aws"], runner=failing)


# --- child objects (security group rules, IAM role policies) -------------------------

SG_ARN = "arn:aws:ec2:eu-west-1:123456789012:security-group/sg-0123456789abcdef0"
ROLE_ARN = "arn:aws:iam::123456789012:role/app-role"
LINKED_ARN = (
    "arn:aws:iam::123456789012:role/aws-service-role/rds.amazonaws.com/AWSServiceRoleForRDS"
)
CHILD_OUTPUT = {
    "describe-security-group-rules": {
        "SecurityGroupRules": [
            {
                "SecurityGroupRuleId": "sgr-00000000000000001",
                "GroupId": "sg-0123456789abcdef0",
                "IsEgress": False,
                "IpProtocol": "tcp",
                "FromPort": 443,
                "ToPort": 443,
            },
            {
                "SecurityGroupRuleId": "sgr-00000000000000002",
                "GroupId": "sg-0123456789abcdef0",
                "IsEgress": True,
                "IpProtocol": "-1",
                "FromPort": -1,
                "ToPort": -1,
            },
        ]
    },
    "list-attached-role-policies": {
        "AttachedPolicies": [
            {
                "PolicyName": "ReadOnlyAccess",
                "PolicyArn": "arn:aws:iam::aws:policy/ReadOnlyAccess",
            }
        ]
    },
    "list-role-policies": {"PolicyNames": ["s3-write"]},
}


def child_runner(calls):
    def run(cmd):
        calls.append(list(cmd))
        return json.dumps(CHILD_OUTPUT[cmd[2]])

    return run


def test_children_use_read_only_commands():
    calls = []
    parents = [d._aws_record(SG_ARN, {"Name": "web"}), d._aws_record(ROLE_ARN, {})]
    d.aws_children(parents, child_runner(calls))
    assert calls == [
        [
            "aws", "ec2", "describe-security-group-rules", "--filters",
            "Name=group-id,Values=sg-0123456789abcdef0", "--region", "eu-west-1",
            "--output", "json",
        ],
        ["aws", "iam", "list-attached-role-policies", "--role-name", "app-role",
         "--output", "json"],
        ["aws", "iam", "list-role-policies", "--role-name", "app-role", "--output", "json"],
    ]  # fmt: skip
    assert all(c[2].startswith(("describe-", "list-")) for c in calls)


def test_children_records_and_import_ids():
    from tfimport import mapping as m

    parents = [d._aws_record(SG_ARN, {"Name": "web"}), d._aws_record(ROLE_ARN, {})]
    children = d.aws_children(parents, child_runner([]))
    got = {(r["tf_type"], r["name"], r["import_id"]) for r in m.map_inventory(children)["mapped"]}
    assert got == {
        ("aws_vpc_security_group_ingress_rule", "web-ingress-tcp-443", "sgr-00000000000000001"),
        ("aws_vpc_security_group_egress_rule", "web-egress-all", "sgr-00000000000000002"),
        (
            "aws_iam_role_policy_attachment",
            "app-role-ReadOnlyAccess",
            "app-role/arn:aws:iam::aws:policy/ReadOnlyAccess",
        ),
        ("aws_iam_role_policy", "app-role-s3-write", "app-role:s3-write"),
    }


def test_service_linked_roles_are_skipped():
    calls = []
    assert d.aws_children([d._aws_record(LINKED_ARN, {})], child_runner(calls)) == []
    assert calls == []


def test_children_only_for_live_discovery(tmp_path, fixtures):
    calls = []

    def runner(cmd):
        calls.append(cmd[2])
        if cmd[1] == "resourcegroupstaggingapi":
            return (fixtures / "aws/tagging.json").read_text()
        raise RuntimeError("AccessDenied")  # the lookup of VPC defaults is best effort

    d.main(["aws", "--no-children", "--no-iam", "-o", str(tmp_path / "a.json")], runner=runner)
    assert calls[0] == "get-resources"
    assert set(calls[1:]) <= {spec[0] for spec in d.EC2_DESCRIBE.values()}
    calls.clear()
    saved = str(fixtures / "aws/tagging.json")
    d.main(["aws", "--input", saved, "-o", str(tmp_path / "b.json")], runner=runner)
    assert calls == []


def test_security_group_filter_is_chunked_at_200_values():
    calls = []
    groups = [
        d._aws_record(f"arn:aws:ec2:eu-west-1:123456789012:security-group/sg-{n:017x}", {})
        for n in range(450)
    ]
    d.aws_children(groups, child_runner(calls))
    sizes = [len(c[4].split("=", 2)[2].split(",")) for c in calls]
    assert sizes == [200, 200, 50]


def test_failing_child_call_warns_and_continues():
    def runner(cmd):
        if cmd[2] == "list-attached-role-policies":
            raise RuntimeError("command failed (254): aws iam ...\nAccessDenied")
        return json.dumps(CHILD_OUTPUT[cmd[2]])

    warnings = []
    children = d.aws_children([d._aws_record(ROLE_ARN, {})], runner, warnings)
    assert [c["native_type"] for c in children] == ["iam:role-policy"]
    assert warnings == ["aws iam list-attached-role-policies failed: AccessDenied"]


def test_rules_listed_by_arn_are_replaced_by_child_records():
    data = {
        "ResourceTagMappingList": [
            {"ResourceARN": SG_ARN, "Tags": []},
            {
                "ResourceARN": "arn:aws:ec2:eu-west-1:123456789012:"
                "security-group-rule/sgr-00000000000000001",
                "Tags": [],
            },
        ]
    }

    def runner(cmd):
        if cmd[1] == "resourcegroupstaggingapi":
            return json.dumps(data)
        if cmd[2] == "describe-security-groups":
            return json.dumps({"SecurityGroups": [{"GroupId": "sg-0123456789abcdef0"}]})
        return json.dumps(CHILD_OUTPUT[cmd[2]])

    args = d.build_parser().parse_args(["aws", "--no-iam"])
    records = d.discover(args, runner)
    rules = [r for r in records if r["native_type"] == "ec2:security-group-rule"]
    assert sorted(r["id"] for r in rules) == ["sgr-00000000000000001", "sgr-00000000000000002"]
    assert all(r["attributes"].get("direction") for r in rules)


# --- IAM roles (not listed by the tagging API) ----------------------------------------

IAM_OUTPUT = {
    "list-roles": {
        "Roles": [
            {"RoleName": "app-role", "Path": "/", "Arn": ROLE_ARN},
            {"RoleName": "other", "Path": "/", "Arn": "arn:aws:iam::123456789012:role/other"},
            {
                "RoleName": "AWSServiceRoleForRDS",
                "Path": "/aws-service-role/rds.amazonaws.com/",
                "Arn": LINKED_ARN,
            },
        ]
    },
    "list-role-tags": {
        "app-role": {"Tags": [{"Key": "env", "Value": "prod"}]},
        "other": {"Tags": [{"Key": "env", "Value": "dev"}]},
    },
}


def iam_runner(calls):
    def run(cmd):
        calls.append(list(cmd))
        out = IAM_OUTPUT[cmd[2]]
        return json.dumps(out[cmd[4]] if cmd[2] == "list-role-tags" else out)

    return run


def test_iam_roles_filtered_by_tag_with_read_only_calls():
    calls = []
    roles = d.aws_iam_roles(["env=prod"], iam_runner(calls))
    assert [(r["native_type"], r["name"], r["tags"]) for r in roles] == [
        ("iam:role", "app-role", {"env": "prod"})
    ]
    assert calls == [
        ["aws", "iam", "list-roles", "--output", "json"],
        ["aws", "iam", "list-role-tags", "--role-name", "app-role", "--output", "json"],
        ["aws", "iam", "list-role-tags", "--role-name", "other", "--output", "json"],
    ]  # service-linked role skipped without a call


def test_iam_roles_without_tag_filter_skip_tag_calls():
    calls = []
    roles = d.aws_iam_roles([], iam_runner(calls))
    assert [r["name"] for r in roles] == ["app-role", "other"]
    assert calls == [["aws", "iam", "list-roles", "--output", "json"]]


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (["env=prod"], True),
        (["env=dev,prod"], True),
        (["env=dev"], False),
        (["env"], True),
        (["env=dev", "team"], False),
    ],
)
def test_tag_filter_semantics(filters, expected):
    assert d._tags_match({"env": "prod"}, filters) is expected


def test_iam_policies_filtered_by_tag_with_read_only_calls():
    arns = [f"arn:aws:iam::123456789012:policy/{n}" for n in ("logs", "other")]
    calls = []

    def runner(cmd):
        calls.append(list(cmd))
        if cmd[2] == "list-policies":
            return json.dumps({"Policies": [{"Arn": a} for a in arns]})
        env = "prod" if cmd[4] == arns[0] else "dev"
        return json.dumps({"Tags": [{"Key": "env", "Value": env}]})

    policies = d.aws_iam_policies(["env=prod"], runner)
    assert [(r["native_type"], r["attributes"]["arn"]) for r in policies] == [
        ("iam:policy", arns[0])
    ]
    list_cmd = ["aws", "iam", "list-policies", "--scope", "Local", "--output", "json"]
    tag_cmd = ["aws", "iam", "list-policy-tags", "--policy-arn"]
    assert calls == [list_cmd, *([*tag_cmd, a, "--output", "json"] for a in arns)]
    calls.clear()
    assert len(d.aws_iam_policies([], runner)) == 2
    assert calls == [list_cmd]


# --- VPC details: defaults, associations, resources that do not exist ------------------

VPC, DOPT = "vpc-0123456789abcdef0", "dopt-0123456789abcdef0"
SUBNET, GHOST = "subnet-0123456789abcdef0", "subnet-0fffffffffffffff0"
MAIN_RTB, RTB = "rtb-0aaaaaaaaaaaaaaa0", "rtb-0bbbbbbbbbbbbbbb0"
VPC_OUTPUT = {
    "describe-vpcs": {"Vpcs": [{"VpcId": VPC, "DhcpOptionsId": DOPT}]},
    "describe-subnets": {"Subnets": [{"SubnetId": SUBNET}]},
    "describe-security-groups": {
        "SecurityGroups": [
            {"GroupId": "sg-0aaaaaaaaaaaaaaa0", "GroupName": "default"},
            {"GroupId": "sg-0bbbbbbbbbbbbbbb0", "GroupName": "web"},
        ]
    },
    "describe-network-acls": {
        "NetworkAcls": [
            {"NetworkAclId": "acl-0aaaaaaaaaaaaaaa0", "IsDefault": True},
            {"NetworkAclId": "acl-0bbbbbbbbbbbbbbb0", "IsDefault": False},
        ]
    },
    "describe-route-tables": {
        "RouteTables": [
            {"RouteTableId": MAIN_RTB, "VpcId": VPC, "Associations": [{"Main": True}]},
            {
                "RouteTableId": RTB,
                "VpcId": VPC,
                "Associations": [
                    {"Main": False, "SubnetId": SUBNET},
                    {"Main": False, "GatewayId": "igw-0123456789abcdef0"},
                    {
                        "Main": False,
                        "SubnetId": GHOST,
                        "AssociationState": {"State": "disassociated"},
                    },
                ],
            },
        ]
    },
}


def ec2_record(kind, rid, name=""):
    arn = f"arn:aws:ec2:eu-west-1:123456789012:{kind}/{rid}"
    return d._aws_record(arn, {"Name": name} if name else {})


def vpc_records():
    return [
        ec2_record("vpc", VPC, "main"),
        ec2_record("dhcp-options", DOPT),
        ec2_record("subnet", SUBNET, "public-a"),
        ec2_record("subnet", GHOST, "public-a"),
        ec2_record("security-group", "sg-0aaaaaaaaaaaaaaa0"),
        ec2_record("security-group", "sg-0bbbbbbbbbbbbbbb0"),
        ec2_record("network-acl", "acl-0aaaaaaaaaaaaaaa0"),
        ec2_record("network-acl", "acl-0bbbbbbbbbbbbbbb0"),
        ec2_record("route-table", MAIN_RTB),
        ec2_record("route-table", RTB),
    ]


def vpc_runner(calls):
    def run(cmd):
        calls.append(list(cmd))
        return json.dumps(VPC_OUTPUT[cmd[2]])

    return run


def test_vpc_details_use_read_only_commands():
    calls = []
    d.aws_vpc_details(vpc_records(), vpc_runner(calls))
    assert sorted(c[2] for c in calls) == sorted(VPC_OUTPUT)
    assert calls[-1] == [
        "aws", "ec2", "describe-vpcs", "--filters", f"Name=vpc-id,Values={VPC}",
        "--region", "eu-west-1", "--output", "json",
    ]  # fmt: skip


def test_vpc_defaults_and_associations_map_to_their_own_types():
    from tfimport import mapping as m

    records, children, _ = d.aws_vpc_details(vpc_records(), vpc_runner([]))
    result = m.map_inventory(records + children)
    assert result["unmapped"] == []
    assert {(r["tf_type"], r["import_id"]) for r in result["mapped"]} == {
        ("aws_vpc", VPC),
        ("aws_vpc_dhcp_options", DOPT),
        ("aws_vpc_dhcp_options_association", VPC),
        ("aws_subnet", SUBNET),
        ("aws_default_security_group", "sg-0aaaaaaaaaaaaaaa0"),
        ("aws_security_group", "sg-0bbbbbbbbbbbbbbb0"),
        ("aws_default_network_acl", "acl-0aaaaaaaaaaaaaaa0"),
        ("aws_network_acl", "acl-0bbbbbbbbbbbbbbb0"),
        ("aws_default_route_table", VPC),
        ("aws_route_table", RTB),
        ("aws_route_table_association", f"{SUBNET}/{RTB}"),
        ("aws_route_table_association", f"igw-0123456789abcdef0/{RTB}"),
    }


def test_resources_ec2_does_not_know_are_dropped():
    records, _, ghosts = d.aws_vpc_details(vpc_records(), vpc_runner([]))
    assert {
        r["attributes"].get("in_vpc") for r in records if "route-table" in r["native_type"]
    } == {VPC}
    assert [r["id"] for r in ghosts] == [GHOST]
    assert GHOST not in {r["id"] for r in records}


def test_failed_lookup_keeps_records_unchanged():
    def denied(cmd):
        raise RuntimeError("AccessDenied")

    warnings = []
    records, children, ghosts = d.aws_vpc_details(vpc_records(), denied, warnings)
    assert (records, children, ghosts) == (vpc_records(), [], [])
    assert len(warnings) == len(VPC_OUTPUT)


def test_default_dhcp_options_get_no_association():
    records = [ec2_record("vpc", VPC)]
    assert d.aws_vpc_details(records, vpc_runner([]))[1] == []


def test_default_security_group_rules_stay_inline():
    records, _, _ = d.aws_vpc_details(
        [ec2_record("security-group", "sg-0aaaaaaaaaaaaaaa0")], vpc_runner([])
    )
    calls = []
    assert d.aws_children(records, child_runner(calls)) == []
    assert calls == []


def test_missing_parent_vpc_is_reported(capsys):
    tagged = {"ResourceTagMappingList": [{"ResourceARN": vpc_records()[-1]["attributes"]["arn"]}]}

    def runner(cmd):
        return json.dumps(tagged if cmd[2] == "get-resources" else VPC_OUTPUT[cmd[2]])

    args = d.build_parser().parse_args(["aws", "--no-iam", "--region", "eu-west-1"])
    d.discover(args, runner)
    assert f"note: {VPC} holds some of these resources" in capsys.readouterr().err


def test_vpc_is_kept_next_to_its_dhcp_options_association(capsys):
    # both have the VPC's ID
    arns = [r["attributes"]["arn"] for r in vpc_records()]
    tagged = {"ResourceTagMappingList": [{"ResourceARN": a} for a in arns]}

    def runner(cmd):
        if cmd[2] == "get-resources":
            return json.dumps(tagged)
        return json.dumps(VPC_OUTPUT.get(cmd[2], {}))

    args = d.build_parser().parse_args(["aws", "--no-iam", "--region", "eu-west-1"])
    types = {r["native_type"] for r in d.discover(args, runner) if r["id"] == VPC}
    assert types == {"ec2:vpc", "ec2:dhcp-options-association"}
    assert "is not in the inventory" not in capsys.readouterr().err


def test_failed_vpc_lookup_says_types_may_be_wrong(capsys):
    tagged = {"ResourceTagMappingList": [{"ResourceARN": SG_ARN}]}

    def runner(cmd):
        if cmd[2] == "get-resources":
            return json.dumps(tagged)
        if cmd[2] == "describe-security-groups":
            raise RuntimeError("command failed (254): aws ...\nRequestLimitExceeded")
        return json.dumps(CHILD_OUTPUT[cmd[2]])

    d.discover(d.build_parser().parse_args(["aws", "--no-iam"]), runner)
    err = capsys.readouterr().err
    assert "INCOMPLETE: aws ec2 describe-security-groups failed: RequestLimitExceeded" in err
    assert "wrong type" in err and "--no-iam" not in err


def test_policy_listed_by_both_apis_appears_once():
    arn = "arn:aws:iam::123456789012:policy/logs"

    def runner(cmd):
        if cmd[2] == "get-resources":  # us-east-1 lists customer-managed policies
            return json.dumps({"ResourceTagMappingList": [{"ResourceARN": arn}]})
        return json.dumps({"Policies": [{"Arn": arn}]} if cmd[2] == "list-policies" else {})

    records = d.discover(d.build_parser().parse_args(["aws"]), runner)
    assert [r["native_type"] for r in records] == ["iam:policy"]


# --- values that identify a resource to tfimport.match -------------------------------

IGW, EIGW, FLOW = "igw-0123456789abcdef0", "eigw-0123456789abcdef0", "fl-0123456789abcdef0"
MATCH_OUTPUT = {
    "describe-vpcs": {"Vpcs": [{"VpcId": VPC, "CidrBlock": "10.0.0.0/16"}]},
    "describe-subnets": {
        "Subnets": [{"SubnetId": SUBNET, "VpcId": VPC, "CidrBlock": "10.0.1.0/24"}]
    },
    "describe-security-groups": {
        "SecurityGroups": [{"GroupId": "sg-0bbbbbbbbbbbbbbb0", "GroupName": "web", "VpcId": VPC}]
    },
    "describe-internet-gateways": {
        "InternetGateways": [{"InternetGatewayId": IGW, "Attachments": [{"VpcId": VPC}]}]
    },
    "describe-egress-only-internet-gateways": {
        "EgressOnlyInternetGateways": [
            {"EgressOnlyInternetGatewayId": EIGW, "Attachments": [{"VpcId": VPC}]},
            {"EgressOnlyInternetGatewayId": "eigw-0fffffffffffffff0", "Attachments": []},
        ]
    },
    "describe-flow-logs": {"FlowLogs": [{"FlowLogId": FLOW, "ResourceId": VPC}]},
}


def match_records():
    return [
        ec2_record("vpc", VPC),
        ec2_record("subnet", SUBNET),
        ec2_record("security-group", "sg-0bbbbbbbbbbbbbbb0"),
        ec2_record("internet-gateway", IGW),
        ec2_record("egress-only-internet-gateway", EIGW),
        ec2_record("vpc-flow-log", FLOW),
    ]


def test_match_values_come_from_read_only_lookups():
    calls = []

    def runner(cmd):
        calls.append(list(cmd))
        return json.dumps(MATCH_OUTPUT[cmd[2]])

    records, _, ghosts = d.aws_vpc_details(match_records(), runner)
    assert ghosts == []
    assert {r["native_type"]: r["attributes"]["match"] for r in records} == {
        "ec2:vpc": {"cidr_block": "10.0.0.0/16"},
        "ec2:subnet": {"vpc_id": VPC, "cidr_block": "10.0.1.0/24"},
        "ec2:security-group": {"vpc_id": VPC, "name": "web"},
        "ec2:internet-gateway": {"vpc_id": VPC},
        "ec2:egress-only-internet-gateway": {"vpc_id": VPC},
        "ec2:vpc-flow-log": {"vpc_id": VPC},
    }
    tail = ["--region", "eu-west-1", "--output", "json"]
    new = {c[2]: c for c in calls}
    assert new["describe-internet-gateways"] == [
        "aws", "ec2", "describe-internet-gateways", "--filters",
        f"Name=internet-gateway-id,Values={IGW}", *tail,
    ]  # fmt: skip
    # this command takes --filter, and the egress-only one has no ID filter at all
    assert new["describe-flow-logs"] == [
        "aws", "ec2", "describe-flow-logs", "--filter", f"Name=flow-log-id,Values={FLOW}", *tail,
    ]  # fmt: skip
    assert new["describe-egress-only-internet-gateways"] == [
        "aws", "ec2", "describe-egress-only-internet-gateways", *tail,
    ]  # fmt: skip


def test_failed_gateway_lookup_is_not_reported_as_incomplete(capsys):
    # Greenfield imports do not need it: a missing permission must not stop them.
    tagged = {
        "ResourceTagMappingList": [
            {"ResourceARN": ec2_record("vpc-flow-log", FLOW)["attributes"]["arn"]}
        ]
    }

    def runner(cmd):
        if cmd[2] == "get-resources":
            return json.dumps(tagged)
        raise RuntimeError("UnauthorizedOperation")

    records = d.discover(d.build_parser().parse_args(["aws", "--no-iam"]), runner)
    err = capsys.readouterr().err
    assert [r["id"] for r in records] == [FLOW]
    assert "INCOMPLETE" not in err and "note: aws ec2 describe-flow-logs failed" in err
