import json

from tfimport import discover as d
from tfimport import mapping as m


def mapped_by_type(result):
    return {r["tf_type"]: r for r in result["mapped"]}


def test_builtin_mapping_files_are_valid():
    for cloud in ("aws", "gcp", "azure"):
        table = m.load_mappings(cloud)
        assert len(table) >= 20
        for key, entry in table.items():
            assert "import_id" in entry, key
            assert ("tf_type" in entry) != ("tf_type_by" in entry), key


def test_aws_import_ids(fixtures):
    recs = d.parse_aws(json.loads((fixtures / "aws/tagging.json").read_text()))
    result = m.map_inventory(recs)
    got = mapped_by_type(result)
    assert got["aws_vpc"]["import_id"] == "vpc-0abc1234"
    assert got["aws_iam_role"]["import_id"] == "app-role"
    assert got["aws_db_instance"]["import_id"] == "orders-db"
    assert got["aws_cloudwatch_log_group"]["import_id"] == "/aws/lambda/worker"
    assert (
        got["aws_sqs_queue"]["import_id"]
        == "https://sqs.eu-west-1.amazonaws.com/123456789012/jobs-queue"
    )
    assert got["aws_lb"]["import_id"].startswith("arn:aws:elasticloadbalancing:")
    assert result["unmapped"] == []


def test_gcp_import_ids_and_unmapped(fixtures):
    recs = d.parse_gcp(json.loads((fixtures / "gcp/assets.json").read_text()))
    result = m.map_inventory(recs)
    got = mapped_by_type(result)
    assert got["google_storage_bucket"]["import_id"] == "demo-assets-bucket"
    assert (
        got["google_compute_subnetwork"]["import_id"]
        == "projects/demo-proj/regions/europe-west1/subnetworks/app-subnet"
    )
    [miss] = result["unmapped"]
    assert miss["unmapped_reason"] == "no mapping for example.googleapis.com/Thing"


def test_azure_variants(fixtures):
    recs = d.parse_azure(json.loads((fixtures / "azure/graph.json").read_text()))
    got = mapped_by_type(m.map_inventory(recs))
    assert "azurerm_linux_virtual_machine" in got
    assert "azurerm_linux_web_app" in got
    assert got["azurerm_virtual_network"]["import_id"].count("/resourceGroups/") == 1


def test_variant_without_match_is_unmapped():
    rec = d.make_record("azure", "microsoft.web/sites", "/x", "x", attributes={"kind": "weird"})
    result = m.map_inventory([rec])
    assert result["unmapped"][0]["unmapped_reason"] == "no tf_type for kind='weird'"


def test_missing_template_field_is_unmapped(tmp_path):
    extra = tmp_path / "extra.json"
    extra.write_text(json.dumps({"x:y": {"tf_type": "aws_x", "import_id": "{nope}"}}))
    rec = d.make_record("aws", "x:y", "1", "one")
    result = m.map_inventory([rec], extra=[extra])
    assert "missing field" in result["unmapped"][0]["unmapped_reason"]


def test_extra_mapping_and_exclude(tmp_path):
    extra = tmp_path / "extra.json"
    extra.write_text(json.dumps({"x:y": {"tf_type": "aws_x", "import_id": "{region}/{id}"}}))
    recs = [
        d.make_record("aws", "x:y", "1", "one", "us-east-1"),
        d.make_record("aws", "iam:role", "r", "r"),
    ]
    result = m.map_inventory(recs, extra=[extra], exclude=["iam:*"])
    assert [r["import_id"] for r in result["mapped"]] == ["us-east-1/1"]


def test_generic_passthrough(fixtures):
    recs = d.parse_generic((fixtures / "generic.csv").read_text())
    got = mapped_by_type(m.map_inventory(recs))
    assert got["github_repository"]["import_id"] == "my-repo"


def test_render_table_lists_unmapped():
    result = {
        "mapped": [{"tf_type": "aws_vpc", "name": "a", "import_id": "vpc-1"}],
        "unmapped": [{"native_type": "z", "id": "1", "unmapped_reason": "no mapping for z"}],
    }
    text = m.render_table(result)
    assert "aws_vpc" in text and "UNMAPPED:" in text


# --- regressions from review -------------------------------------------------


def test_aws_subtype_mappings():
    def mapped(arn):
        return m.map_inventory([d._aws_record(arn, {})])

    classic = mapped("arn:aws:elasticloadbalancing:r:1:loadbalancer/old-elb")["mapped"][0]
    assert (classic["tf_type"], classic["import_id"]) == ("aws_elb", "old-elb")
    assert mapped("arn:aws:lambda:r:1:function:f:1")["unmapped"]
    assert mapped("arn:aws:dynamodb:r:1:table/t/stream/x")["unmapped"]
    q = mapped("arn:aws-cn:sqs:cn-north-1:123:q")["mapped"][0]
    assert q["import_id"] == "https://sqs.cn-north-1.amazonaws.com.cn/123/q"


def test_gcp_dns_and_service_account_ids(fixtures):
    recs = d.parse_gcp(json.loads((fixtures / "gcp/assets.json").read_text()))
    got = {r["import_id"] for r in m.map_inventory(recs)["mapped"]}
    assert "projects/demo-proj/managedZones/example-zone" in got
    assert "projects/demo-proj/serviceAccounts/ci@demo-proj.iam.gserviceaccount.com" in got
    assert "projects/demo-proj/locations/europe-west1-b/clusters/gke-1" in got


def test_service_account_without_email_is_unmapped():
    rec = d.make_record(
        "gcp",
        "iam.googleapis.com/ServiceAccount",
        "projects/p/serviceAccounts/1",
        "x",
        attributes={"project": "p"},
    )
    assert "email" in m.map_inventory([rec])["unmapped"][0]["unmapped_reason"]


# --- regressions from the branch review ---------------------------------------


def test_cloud_functions_use_documented_import_format():
    rec = d.parse_gcp(
        [
            {
                "name": "//cloudfunctions.googleapis.com/projects/p/locations/"
                "europe-west1/functions/fn",
                "assetType": "cloudfunctions.googleapis.com/CloudFunction",
                "location": "europe-west1",
            }
        ]
    )
    [mapped] = m.map_inventory(rec)["mapped"]
    assert mapped["import_id"] == "p/europe-west1/fn"


def test_rds_mappings_warn_about_shared_arn_shapes():
    table = m.load_mappings("aws")
    assert "Aurora" in table["rds:db"]["note"]
    assert "Neptune" in table["rds:cluster"]["note"]


def test_azure_service_plan_maps_to_arm_id():
    rid = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Web/serverfarms/plan"
    rec = d.make_record("azure", "microsoft.web/serverfarms", rid, "plan")
    [mapped] = m.map_inventory([rec])["mapped"]
    assert (mapped["tf_type"], mapped["import_id"]) == ("azurerm_service_plan", rid)


# --- companion resources ------------------------------------------------------------

S3_COMPANIONS = {
    "aws_s3_bucket_versioning",
    "aws_s3_bucket_server_side_encryption_configuration",
    "aws_s3_bucket_public_access_block",
    "aws_s3_bucket_ownership_controls",
}


def bucket_record():
    return d._aws_record("arn:aws:s3:::example-bucket", {})


def test_s3_bucket_brings_companions_imported_by_bucket_name():
    mapped = m.map_inventory([bucket_record()])["mapped"]
    assert mapped[0]["tf_type"] == "aws_s3_bucket"
    companions = mapped[1:]
    assert {r["tf_type"] for r in companions} == S3_COMPANIONS
    assert {r["import_id"] for r in companions} == {"example-bucket"}
    assert {r["companion_of"] for r in companions} == {"aws_s3_bucket example-bucket"}
    assert "companions" not in mapped[0]


def test_companions_can_be_skipped_or_excluded():
    assert len(m.map_inventory([bucket_record()], companions=False)["mapped"]) == 1
    result = m.map_inventory([bucket_record()], exclude=["aws_s3_bucket_ownership_*"])
    assert {r["tf_type"] for r in result["mapped"][1:]} == S3_COMPANIONS - {
        "aws_s3_bucket_ownership_controls"
    }


def test_excluding_a_parent_drops_its_children():
    sg = d._aws_record("arn:aws:ec2:eu-west-1:123456789012:security-group/sg-0123456789abcdef0", {})
    rule = d.make_record(
        "aws",
        "ec2:security-group-rule",
        "sgr-00000000000000001",
        "web-ingress-tcp-443",
        attributes={"direction": "ingress", "parent": sg["id"]},
    )
    assert m.map_inventory([sg, rule], exclude=["ec2:security-group"])["mapped"] == []


def test_rule_without_direction_explains_why():
    rule = d._aws_record(
        "arn:aws:ec2:eu-west-1:123456789012:security-group-rule/sgr-00000000000000001", {}
    )
    [unmapped] = m.map_inventory([rule])["unmapped"]
    assert "live discovery" in unmapped["unmapped_reason"]


def test_optional_s3_companions_carry_a_note():
    notes = {r["tf_type"]: r.get("note", "") for r in m.map_inventory([bucket_record()])["mapped"]}
    assert "non-existent remote object" in notes["aws_s3_bucket_ownership_controls"]
    assert "non-existent remote object" in notes["aws_s3_bucket_public_access_block"]
    assert notes["aws_s3_bucket_versioning"] == ""


def test_flow_log_egress_only_gateway_and_db_subnet_group():
    base = "arn:aws:{}:eu-west-1:123456789012:{}"
    arns = {
        "aws_flow_log": ("ec2", "vpc-flow-log/fl-0123456789abcdef0"),
        "aws_egress_only_internet_gateway": (
            "ec2",
            "egress-only-internet-gateway/eigw-0123456789abcdef0",
        ),
        "aws_db_subnet_group": ("rds", "subgrp:orders"),
    }
    recs = [d._aws_record(base.format(*parts), {}) for parts in arns.values()]
    got = {r["tf_type"]: r["import_id"] for r in m.map_inventory(recs)["mapped"]}
    assert got == {
        "aws_flow_log": "fl-0123456789abcdef0",
        "aws_egress_only_internet_gateway": "eigw-0123456789abcdef0",
        "aws_db_subnet_group": "orders",
    }


def test_excluding_a_type_covers_vpc_defaults_but_not_its_rules():
    ec2 = "arn:aws:ec2:eu-west-1:123456789012:"
    group = d._aws_record(f"{ec2}security-group/sg-0123456789abcdef0", {})
    table = d._aws_record(f"{ec2}route-table/rtb-0123456789abcdef0", {})
    rule = d.make_record("aws", "ec2:security-group-rule", "sgr-1", "r", "eu-west-1")
    rule["attributes"] = {"direction": "ingress", "parent": "sg-0fffffffffffffff0"}
    recs = [
        {**group, "native_type": "ec2:security-group/default"},
        {**table, "native_type": "ec2:route-table/main"},
        rule,
    ]
    exclude = ["ec2:security-group", "ec2:route-table"]
    result = m.map_inventory(recs, exclude=exclude)
    assert [r["import_id"] for r in result["mapped"]] == ["sgr-1"]
    assert result["unmapped"] == []
