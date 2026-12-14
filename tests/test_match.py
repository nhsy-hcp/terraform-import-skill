"""Matching configured resources that no state holds to live ones."""

import copy
import io
import json
import re

import pytest
from tfimport import mapping
from tfimport import match as m
from tfimport.discover import _aws_record, make_record

VPC, DECOY = "vpc-0aaaaaaaaaaaaaaa0", "vpc-0bbbbbbbbbbbbbbb0"
REGION = "eu-west-1"
UNKNOWN = object()


def live(kind, rid, label="", native=None, tags=None, **match):
    tags = {**({"Name": label} if label else {}), **(tags or {})}
    rec = _aws_record(f"arn:aws:ec2:{REGION}:123456789012:{kind}/{rid}", tags)
    rec["native_type"] = native or rec["native_type"]
    rec["attributes"]["match"] = match
    if native == "ec2:route-table/main":
        rec["attributes"]["vpc_id"] = match["vpc_id"]
    return rec


def child(native, rid, parent, **match):
    return make_record("aws", native, rid, rid, REGION, {}, {"parent": parent, "match": match})


def inventory(*records):
    result = mapping.map_inventory(records)
    assert result["unmapped"] == []
    return result["mapped"]


def change(address, _actions=("create",), _importing=None, _before=None, **after):
    """One `resource_changes` entry; UNKNOWN values are known only after apply."""
    unknown = {k: True for k, v in after.items() if v is UNKNOWN}
    body = {
        "actions": list(_actions),
        "before": _before,
        "after": {k: v for k, v in after.items() if v is not UNKNOWN},
        "after_unknown": unknown,
    }
    if _importing:
        body["importing"] = {"id": _importing}
    tf_type = re.search(r"(?:^|\.)((?:aws|null|random|google)_\w+)\.", address).group(1)
    return {"address": address, "mode": "managed", "type": tf_type, "change": body}


def plan(*changes, errored=False):
    return {"planned_values": {}, "errored": errored, "resource_changes": list(changes)}


def run(the_plan, records, written=None, **decisions):
    state = {"seen": {}, "match": {}, "skip": [], **decisions}
    return m.build_report(the_plan, records, written or {}, state)


def group_of(report, address):
    groups = [
        g
        for g in ("matched", "imported", "skipped", *m.OPEN_GROUPS)
        if address in {e["address"] for e in report[g]}
    ]
    assert len(groups) == 1, groups
    return groups[0], next(e for e in report[groups[0]] if e["address"] == address)


def one(configured, *records, **kwargs):
    return group_of(run(plan(configured), inventory(*records), **kwargs), configured["address"])


# --- each rule


S3 = "arn:aws:s3:::demo-bucket"
ROLE = "arn:aws:iam::123456789012:role/app-role"
POLICY = "arn:aws:iam::123456789012:policy/team/logs"
LOGS = f"arn:aws:logs:{REGION}:123456789012:log-group:/app/web"


@pytest.mark.parametrize(
    ("configured", "record", "import_id"),
    [
        (change("aws_s3_bucket.b", bucket="demo-bucket"), _aws_record(S3, {}), "demo-bucket"),
        (change("aws_iam_role.r", name="app-role"), _aws_record(ROLE, {}), "app-role"),
        (change("aws_iam_policy.p", name="logs"), _aws_record(POLICY, {}), POLICY),
        (change("aws_cloudwatch_log_group.l", name="/app/web"), _aws_record(LOGS, {}), "/app/web"),
        (
            change("aws_iam_role_policy_attachment.a", role="r", policy_arn="arn:p"),
            child("iam:role-policy-attachment", "r/arn:p", "r"),
            "r/arn:p",
        ),
        (
            change(
                "aws_route_table_association.a", subnet_id="s", route_table_id="t", gateway_id=None
            ),
            child("ec2:route-table-association", "s/t", "t"),
            "s/t",
        ),
        (
            change(
                "aws_route_table_association.g",
                subnet_id=None,
                route_table_id="t",
                gateway_id="igw",
            ),
            child("ec2:route-table-association", "igw/t", "t"),
            "igw/t",
        ),
        (
            change("aws_subnet.s", vpc_id=VPC, cidr_block="10.0.1.0/24"),
            live("subnet", "subnet-1", vpc_id=VPC, cidr_block="10.0.1.0/24"),
            "subnet-1",
        ),
        (
            change("aws_security_group.web", vpc_id=VPC, name="web"),
            live("security-group", "sg-1", vpc_id=VPC, name="web"),
            "sg-1",
        ),
        (
            change("aws_default_security_group.d", vpc_id=VPC),
            live(
                "security-group",
                "sg-0",
                native="ec2:security-group/default",
                vpc_id=VPC,
                name="default",
            ),
            "sg-0",
        ),
        (
            change("aws_default_network_acl.d", default_network_acl_id="acl-0"),
            live("network-acl", "acl-0", native="ec2:network-acl/default", vpc_id=VPC),
            "acl-0",
        ),
        (
            change("aws_default_route_table.d", default_route_table_id="rtb-0"),
            live("route-table", "rtb-0", native="ec2:route-table/main", vpc_id=VPC),
            VPC,
        ),
        (
            change("aws_route_table.t", vpc_id=VPC, tags={"Name": "public"}),
            live("route-table", "rtb-1", "public", vpc_id=VPC),
            "rtb-1",
        ),
        (
            change("aws_network_acl.n", vpc_id=VPC, tags={"Name": "public"}),
            live("network-acl", "acl-1", "public", vpc_id=VPC),
            "acl-1",
        ),
        (
            change("aws_internet_gateway.i", vpc_id=VPC),
            live("internet-gateway", "igw-1", vpc_id=VPC),
            "igw-1",
        ),
        (
            change("aws_egress_only_internet_gateway.i", vpc_id=VPC),
            live("egress-only-internet-gateway", "eigw-1", vpc_id=VPC),
            "eigw-1",
        ),
        (change("aws_flow_log.f", vpc_id=VPC), live("vpc-flow-log", "fl-1", vpc_id=VPC), "fl-1"),
    ],
    ids=lambda v: v["address"] if isinstance(v, dict) and "address" in v else "",
)
def test_rules_find_the_live_resource(configured, record, import_id):
    group, entry = one(configured, record)
    assert (group, entry["import_id"]) == ("matched", import_id)
    assert entry["strength"] in ("exact", "strong")


def test_bucket_companions_match_by_bucket_name():
    types = (
        "versioning",
        "public_access_block",
        "ownership_controls",
        "server_side_encryption_configuration",
    )
    changes = [change(f"aws_s3_bucket_{t}.b", bucket="demo-bucket") for t in types]
    report = run(plan(*changes), inventory(_aws_record(S3, {})))
    assert {e["import_id"] for e in report["matched"]} == {"demo-bucket"}
    assert len(report["matched"]) == 4


@pytest.mark.parametrize(
    ("configured", "import_id"),
    [
        (
            change("aws_route.r", route_table_id="rtb-1", destination_cidr_block="0.0.0.0/0"),
            "rtb-1_0.0.0.0/0",
        ),
        (
            change(
                "aws_route.r",
                route_table_id="rtb-1",
                destination_cidr_block="",
                destination_ipv6_cidr_block="::/0",
            ),
            "rtb-1_::/0",
        ),
        (
            change("aws_route.r", route_table_id="rtb-1", destination_prefix_list_id="pl-1"),
            "rtb-1_pl-1",
        ),
        (
            change(
                "aws_network_acl_rule.r",
                network_acl_id="acl-1",
                rule_number=100,
                protocol="-1",
                egress=False,
            ),
            "acl-1:100:-1:false",
        ),
    ],
)
def test_objects_discovery_does_not_list_get_a_built_id(configured, import_id):
    group, entry = one(configured)
    assert (group, entry["import_id"], entry["strength"]) == ("matched", import_id, "unverified")


def test_name_tag_alone_is_a_weak_match():
    configured = change("aws_vpc.main", tags={"Name": "shop"}, cidr_block="10.0.0.0/16")
    group, entry = one(configured, live("vpc", VPC, "shop", cidr_block="10.0.0.0/16"))
    assert (group, entry["import_id"], entry["strength"]) == ("matched", VPC, "weak")


# --- never guess


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        ({"cidr_block": "10.9.0.0/16"}, "cidr_block: config '10.9.0.0/16', live '10.0.0.0/16'"),
        ({"tags": {"Name": "shop", "env": "stage"}}, "tag env: config 'stage', live 'prod'"),
        ({"tags": {"Name": "shop", "team": "x"}}, "tag team: config 'x', live None"),
        ({"region": "eu-west-2"}, "region: config 'eu-west-2', live 'eu-west-1'"),
    ],
)
def test_any_known_value_that_disagrees_blocks_a_match(configured, expected):
    # The inventory may hold only prod while the config is for stage.
    record = live("vpc", VPC, "shop", tags={"env": "prod"}, cidr_block="10.0.0.0/16")
    group, entry = one(change("aws_vpc.main", **{"tags": {"Name": "shop"}, **configured}), record)
    assert group == "ambiguous"
    assert entry["candidates"][0]["disagrees"] == [expected]


def test_an_exact_id_with_a_different_tag_is_not_accepted_silently():
    configured = change("aws_s3_bucket.b", bucket="demo-bucket", tags={"env": "stage"})
    group, _ = one(configured, _aws_record(S3, {"env": "prod"}))
    assert group == "ambiguous"


def test_two_live_candidates_are_never_decided():
    vpcs = [live("vpc", v, "shop", cidr_block="10.0.0.0/16") for v in (VPC, DECOY)]
    group, entry = one(change("aws_vpc.main", tags={"Name": "shop"}), *vpcs)
    assert group == "ambiguous"
    assert [c["import_id"] for c in entry["candidates"]] == [VPC, DECOY]


def test_two_configured_resources_for_one_live_one_are_never_decided():
    changes = [change(f"aws_s3_bucket.{n}", bucket="demo-bucket") for n in "ab"]
    report = run(plan(*changes), inventory(_aws_record(S3, {})))
    assert report["matched"] == [] and report["approval"] is None
    assert {e["address"] for e in report["ambiguous"]} == {"aws_s3_bucket.a", "aws_s3_bucket.b"}


def test_the_users_choice_wins_a_tie():
    changes = [change(f"aws_s3_bucket.{n}", bucket="demo-bucket") for n in "ab"]
    records = inventory(_aws_record(S3, {}))
    report = run(plan(*changes), records, match={"aws_s3_bucket.a": "demo-bucket"})
    assert [(e["address"], e["strength"]) for e in report["matched"]] == [
        ("aws_s3_bucket.a", "manual")
    ]
    assert group_of(report, "aws_s3_bucket.b")[0] == "ambiguous"


def test_a_live_resource_already_imported_is_not_offered_again():
    imported = change("aws_vpc.one", ["no-op"], VPC, {"id": VPC}, id=VPC)
    second = change("aws_vpc.two", tags={"Name": "shop"})
    report = run(plan(imported, second), inventory(live("vpc", VPC, "shop")))
    assert group_of(report, "aws_vpc.two")[0] == "missing"
    assert report["leftover"] == []


def test_name_tag_is_not_used_while_a_stronger_rule_waits():
    configured = change(
        "aws_subnet.a", vpc_id=UNKNOWN, cidr_block="10.0.1.0/24", tags={"Name": "a"}
    )
    record = live("subnet", "subnet-9", "a", vpc_id=DECOY, cidr_block="10.0.1.0/24")
    group, entry = one(configured, record)
    assert group == "unresolved" and "vpc_id" in entry["reason"]


def test_name_prefix_is_left_to_the_user_with_candidates():
    configured = change("aws_iam_role.r", name=UNKNOWN, name_prefix="app-")
    other = _aws_record("arn:aws:iam::123456789012:role/other", {})
    group, entry = one(configured, _aws_record(ROLE, {}), other)
    assert group == "unresolved" and "name_prefix 'app-'" in entry["reason"]
    assert [c["import_id"] for c in entry["candidates"]] == ["app-role"]


def test_other_clouds_only_get_suggestions():
    record = make_record("gcp", "storage.googleapis.com/Bucket", "b1", "b1", "eu", {"Name": "b1"})
    record |= {"tf_type": "google_storage_bucket", "import_id": "b1"}
    configured = change("google_storage_bucket.b", name="b1", tags={"Name": "b1"})
    report = run(plan(configured), [record])
    assert group_of(report, "google_storage_bucket.b")[0] != "matched"


# --- defaults under their ordinary type


def test_main_route_table_configured_as_an_ordinary_one_imports_by_its_own_id():
    main = live("route-table", "rtb-0", "main", native="ec2:route-table/main", vpc_id=VPC)
    configured = change("aws_route_table.main", vpc_id=VPC, tags={"Name": "main"})
    report = run(plan(configured), inventory(main))
    assert group_of(report, "aws_route_table.main")[1]["import_id"] == "rtb-0"
    assert report["leftover"] == []  # or it would be imported twice


# --- groups


def test_missing_needs_a_fully_known_identity():
    group, entry = one(change("aws_s3_bucket.b", bucket="gone"), _aws_record(S3, {}))
    assert group == "missing" and "import ID gone" in entry["reason"]
    group, entry = one(change("aws_s3_bucket.b", bucket="b", region="us-east-1"), live("vpc", VPC))
    assert group == "missing" and "us-east-1 is not in this inventory" in entry["reason"]


@pytest.mark.parametrize(
    "address", ["null_resource.n", "random_pet.p", "aws_main_route_table_association.m"]
)
def test_what_cannot_be_imported_is_unsupported(address):
    assert one(change(address))[0] == "unsupported"


def test_failed_plan_never_counts_as_finished_and_lists_what_it_left_out():
    vpc = change("aws_vpc.main", ["no-op"], VPC, {"id": VPC}, id=VPC)
    state = {
        "seen": {"aws_vpc.main": "aws_vpc", "aws_subnet.a": "aws_subnet"},
        "match": {},
        "skip": [],
    }
    records = inventory(live("vpc", VPC))
    report = m.build_report(plan(vpc, errored=True), records, {}, state)
    assert not report["finished"] and report["stuck"]
    assert [e["address"] for e in report["blocked"]] == ["aws_subnet.a"]
    assert "PLAN FAILED" in m.render(report)
    # a plan that worked is complete: the subnet is no longer configured
    report = m.build_report(plan(vpc), records, {}, state)
    assert report["finished"] and report["blocked"] == []


def test_failed_plan_without_anything_open_is_not_finished():
    assert not run(plan(errored=True), [])["finished"]


def test_replaced_resource_must_be_fixed_first():
    res = change("aws_vpc.main", ["delete", "create"], VPC, {"id": VPC}, id=UNKNOWN)
    report = run(plan(res), inventory(live("vpc", VPC)))
    assert group_of(report, "aws_vpc.main")[0] == "replaced"
    assert not report["finished"]


def test_leftover_rules_of_a_matched_parent_are_marked_inline():
    records = inventory(
        live("security-group", "sg-1", vpc_id=VPC, name="web"),
        {
            **child("ec2:security-group-rule", "sgr-1", "sg-1"),
            "attributes": {"parent": "sg-1", "direction": "ingress"},
        },
        live("subnet", "subnet-1"),
    )
    report = run(plan(change("aws_security_group.web", vpc_id=VPC, name="web")), records)
    notes = {e["import_id"]: e.get("note") for e in report["leftover"]}
    assert "inline" in notes["sgr-1"] and notes["subnet-1"] is None


# --- what an import would change


def test_changes_show_old_and_new_but_mask_sensitive_values():
    before = {"id": "x", "engine": "a", "password": "old-secret", "env": {"K": "s3cret", "L": "1"}}
    after = {"id": "x", "engine": "b", "password": "new-secret", "env": {"K": "other", "L": "2"}}
    res = change("aws_db_instance.d", ["update"], "x", before, **after)
    res["change"] |= {
        "before_sensitive": {"password": True, "env": {"K": True}},
        "after_sensitive": {"password": True, "env": {"K": True}},
    }
    report = run(plan(res), [])
    text = m.render(report) + json.dumps(report)
    assert "secret" not in text and "s3cret" not in text and '"other"' not in text
    got = {c["attribute"]: (c["live"], c["config"]) for c in report["imported"][0]["changes"]}
    assert got == {
        "engine": ("a", "b"),
        "env": ({"K": "(sensitive)", "L": "1"}, {"K": "(sensitive)", "L": "2"}),
        "password": ("(sensitive)", "(sensitive)"),
    }


def test_changes_that_can_remove_live_rules_are_flagged():
    before = {"id": "sg-1", "ingress": [{"from_port": 22}], "description": "a"}
    res = change(
        "aws_security_group.s", ["update"], "sg-1", before, id="sg-1", ingress=[], description="b"
    )
    flagged = {c["attribute"]: "warning" in c for c in run(plan(res), [])["imported"][0]["changes"]}
    assert flagged == {"ingress": True, "description": False}


# --- rounds, approval and choices, through the CLI


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    def call(the_plan, records, *flags):
        (tmp_path / "mapped.json").write_text(json.dumps({"mapped": records}))
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(the_plan)))
        m.main(
            [
                str(tmp_path / "mapped.json"),
                "--dir",
                str(tmp_path),
                "--decisions",
                str(tmp_path / "state.json"),
                "-o",
                str(tmp_path / "r.json"),
                *flags,
            ]
        )
        capsys.readouterr()
        return json.loads((tmp_path / "r.json").read_text())

    call.blocks = lambda: m.read_blocks(tmp_path / "imports_match.tf")
    call.file = tmp_path / "imports_match.tf"
    return call


BUCKETS = [change(f"aws_s3_bucket.{n}", bucket=f"demo-{n}") for n in "ab"]


def buckets(*names):
    return mapping.map_inventory(
        [_aws_record(f"arn:aws:s3:::demo-{n}", {}) for n in names], companions=False
    )["mapped"]


def test_nothing_is_written_without_the_code_of_the_report_shown(cli):
    report = cli(plan(BUCKETS[0]), buckets("a", "b"))
    assert report["approval"] and not cli.file.exists()
    # a second bucket appeared after the user approved: the old code must not cover it
    with pytest.raises(SystemExit, match="does not cover the current matches"):
        cli(plan(*BUCKETS), buckets("a", "b"), "--write", report["approval"])
    assert not cli.file.exists()
    cli(plan(BUCKETS[0]), buckets("a", "b"), "--write", report["approval"])
    assert cli.blocks() == {"aws_s3_bucket.a": "demo-a"}


def test_later_rounds_keep_earlier_blocks(cli):
    cli(
        plan(BUCKETS[0]),
        buckets("a", "b"),
        "--write",
        cli(plan(BUCKETS[0]), buckets("a", "b"))["approval"],
    )
    done = change("aws_s3_bucket.a", ["no-op"], "demo-a", {"id": "demo-a"}, id="demo-a")
    second = plan(done, BUCKETS[1])
    report = cli(second, buckets("a", "b"))
    assert [e["address"] for e in report["matched"]] == ["aws_s3_bucket.b"]
    cli(second, buckets("a", "b"), "--write", report["approval"])
    assert cli.blocks() == {"aws_s3_bucket.a": "demo-a", "aws_s3_bucket.b": "demo-b"}
    done_b = change("aws_s3_bucket.b", ["no-op"], "demo-b", {"id": "demo-b"}, id="demo-b")
    assert cli(plan(done, done_b), buckets("a", "b"))["finished"]


def test_a_skipped_resource_loses_its_block_and_is_not_proposed_again(cli):
    both = plan(*BUCKETS)
    cli(both, buckets("a", "b"), "--write", cli(both, buckets("a", "b"))["approval"])
    # the import of b failed, so the next plan leaves it out
    done = change("aws_s3_bucket.a", ["no-op"], "demo-a", {"id": "demo-a"}, id="demo-a")
    failed = plan(done, errored=True)
    assert [e["address"] for e in cli(failed, buckets("a", "b"))["blocked"]] == ["aws_s3_bucket.b"]
    report = cli(failed, buckets("a", "b"), "--skip", "aws_s3_bucket.b")
    assert [e["address"] for e in report["remove"]] == ["aws_s3_bucket.b"]
    cli(failed, buckets("a", "b"), "--write", report["approval"])
    assert cli.blocks() == {"aws_s3_bucket.a": "demo-a"}
    report = cli(plan(done, BUCKETS[1]), buckets("a", "b"))
    assert report["finished"] and report["will_create"] == ["aws_s3_bucket.b"]


def test_a_wrong_id_can_be_corrected_after_the_plan_failed(cli):
    both = plan(*BUCKETS)
    cli(both, buckets("a", "b"), "--write", cli(both, buckets("a", "b"))["approval"])
    done = change("aws_s3_bucket.a", ["no-op"], "demo-a", {"id": "demo-a"}, id="demo-a")
    failed = plan(done, errored=True)
    report = cli(failed, buckets("a", "b"), "--match", "aws_s3_bucket.b=other")
    cli(failed, buckets("a", "b"), "--write", report["approval"])
    assert cli.blocks()["aws_s3_bucket.b"] == "other"


def test_choices_for_for_each_keys_and_ids_with_equals_signs(cli):
    address = 'module.m["a=b"].aws_s3_bucket.b["x]y"]'
    the_plan = plan(change(address, bucket=UNKNOWN))
    report = cli(the_plan, [], "--match", f"{address}=id=1")
    cli(the_plan, [], "--write", report["approval"])
    assert cli.blocks() == {address: "id=1"}


def test_choices_must_name_a_planned_address(cli):
    with pytest.raises(SystemExit, match="is not in the plan"):
        cli(plan(*BUCKETS), buckets("a"), "--skip", "aws_s3_bucket.typo")


def test_a_file_written_by_hand_is_left_alone(cli):
    cli.file.write_text('import {\n  to = aws_vpc.x\n  id = "vpc-1"\n}\n')
    with pytest.raises(SystemExit, match="not written by this tool"):
        cli(plan(*BUCKETS), buckets("a"))


@pytest.mark.parametrize(
    ("text", "message"), [("", "no plan JSON"), ('{"values": {}}', "saved plan")]
)
def test_other_input_is_a_message(text, message, tmp_path, monkeypatch):
    (tmp_path / "mapped.json").write_text('{"mapped": []}')
    monkeypatch.setattr("sys.stdin", io.StringIO(text))
    with pytest.raises(SystemExit, match=message):
        m.main([str(tmp_path / "mapped.json")])


# --- a whole VPC, with a decoy that has the same names and CIDRs


def vpc_records(vpc, n):
    return [
        live("vpc", vpc, "shop", cidr_block="10.0.0.0/16"),
        live("subnet", f"subnet-{n}", "shop-a", vpc_id=vpc, cidr_block="10.0.1.0/24"),
        live("route-table", f"rtb-{n}", "shop-public", vpc_id=vpc),
        live("route-table", f"rtb-m{n}", "shop-default", native="ec2:route-table/main", vpc_id=vpc),
        child("ec2:route-table-association", f"subnet-{n}/rtb-{n}", f"rtb-{n}"),
    ]


def simulated_plan(blocks):
    """What Terraform plans for a small VPC module, given the import blocks so far."""
    ids = {a.rsplit(".", 1)[-1]: i for a, i in blocks.items()}

    def ref(name):
        return ids.get(name, UNKNOWN)

    main = f"rtb-m{1 if ref('this') == VPC else 2}" if "this" in ids else UNKNOWN
    configured = {
        "module.net.aws_vpc.this": {"cidr_block": "10.0.0.0/16", "tags": {"Name": "shop"}},
        "module.net.aws_subnet.a": {
            "vpc_id": ref("this"),
            "cidr_block": "10.0.1.0/24",
            "tags": {"Name": "shop-a"},
        },
        "module.net.aws_route_table.public": {
            "vpc_id": ref("this"),
            "tags": {"Name": "shop-public"},
        },
        "module.net.aws_default_route_table.main": {
            "default_route_table_id": main,
            "tags": {"Name": "shop-default"},
        },
        "module.net.aws_route_table_association.x": {
            "subnet_id": ref("a"),
            "route_table_id": ref("public"),
        },
        "module.net.aws_route.igw": {
            "route_table_id": ref("public"),
            "destination_cidr_block": "0.0.0.0/0",
        },
    }
    changes = []
    for address, after in configured.items():
        if address in blocks:
            after = copy.deepcopy({k: v for k, v in after.items() if v is not UNKNOWN})
            changes.append(change(address, ["no-op"], blocks[address], after, **after))
        else:
            changes.append(change(address, **after))
    return plan(*changes)


def test_a_vpc_next_to_an_identical_one_is_imported_completely(cli):
    records = inventory(*vpc_records(VPC, 1), *vpc_records(DECOY, 2))
    report = cli(simulated_plan({}), records)
    assert report["matched"] == [] and report["stuck"]
    assert group_of(report, "module.net.aws_vpc.this")[0] == "ambiguous"
    flags = ["--match", f"module.net.aws_vpc.this={VPC}"]
    rounds = 0
    while not report["finished"]:
        rounds += 1
        assert rounds < 6
        report = cli(simulated_plan(cli.blocks()), records, *flags)
        flags = []
        if report["approval"]:
            cli(simulated_plan(cli.blocks()), records, "--write", report["approval"])
    assert cli.blocks() == {
        "module.net.aws_vpc.this": VPC,
        "module.net.aws_subnet.a": "subnet-1",
        "module.net.aws_route_table.public": "rtb-1",
        "module.net.aws_default_route_table.main": VPC,
        "module.net.aws_route_table_association.x": "subnet-1/rtb-1",
        "module.net.aws_route.igw": "rtb-1_0.0.0.0/0",
    }
    # everything left over belongs to the decoy
    assert {e["import_id"] for e in report["leftover"]} == {
        DECOY,
        "subnet-2",
        "rtb-2",
        "subnet-2/rtb-2",
    }


def test_two_flow_logs_in_one_vpc_are_never_decided():
    logs = [live("vpc-flow-log", f"fl-{n}", vpc_id=VPC) for n in (1, 2)]
    group, entry = one(change("aws_flow_log.f", vpc_id=VPC), *logs)
    assert group == "ambiguous" and len(entry["candidates"]) == 2


def test_two_configured_resources_with_one_name_tag_are_never_decided():
    changes = [change(f"aws_vpc.{n}", tags={"Name": "shop"}) for n in "ab"]
    report = run(plan(*changes), inventory(live("vpc", VPC, "shop")))
    assert report["matched"] == []
    assert "several configured resources" in report["ambiguous"][0]["reason"]


def test_state_only_settings_are_labelled():
    before = {"id": "b", "force_destroy": False, "acl": "private"}
    res = change("aws_s3_bucket.b", ["update"], "b", before, id="b", force_destroy=True, acl="x")
    report = run(plan(res), [])
    notes = {c["attribute"]: "note" in c for c in report["imported"][0]["changes"]}
    assert notes == {"force_destroy": True, "acl": False}
    assert "nothing changes in AWS" in m.render(report)


def test_candidates_of_waiting_resources_show_only_when_nothing_else_moves():
    waiting = change("aws_subnet.a", vpc_id=UNKNOWN, cidr_block="10.0.1.0/24")
    records = inventory(live("subnet", "subnet-1", cidr_block="10.0.1.0/24"), _aws_record(S3, {}))
    bucket = change("aws_s3_bucket.b", bucket="demo-bucket")
    assert "? subnet-1" not in m.render(run(plan(waiting, bucket), records))
    assert "? subnet-1" in m.render(run(plan(waiting), records))  # stuck: the user must choose
