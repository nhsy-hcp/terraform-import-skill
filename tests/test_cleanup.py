import pytest
from tfimport import cleanup as c
from tfimport.gen_imports import parse_import_blocks


def run(fixtures):
    imports = parse_import_blocks((fixtures / "aws/imports.tf").read_text())
    return c.clean((fixtures / "aws/generated.tf").read_text(), imports)


def test_golden_output(fixtures):
    cleaned, _ = run(fixtures)
    assert cleaned == (fixtures / "aws/cleaned.tf").read_text()


def test_summary(fixtures):
    _, summary = run(fixtures)
    assert summary["removed_null"] == 4
    assert summary["removed_by_rule"] == [
        "aws_instance.web_1.ipv6_address_count",
        "aws_instance.web_1.ipv6_addresses",
    ]
    assert summary["sensitive"] == ["aws_db_instance.orders_db.password"]
    assert (
        "aws_instance.web_1.vpc_security_group_ids -> aws_security_group.web.id"
        in (summary["references"])
    )
    assert len(summary["references"]) == 5


def test_no_self_reference():
    imports = [("aws_s3_bucket", "logs", "logs-bucket")]
    text = 'resource "aws_s3_bucket" "logs" {\n  bucket = "logs-bucket"\n}\n'
    cleaned, summary = c.clean(text, imports, rules={})
    assert 'bucket = "logs-bucket"' in cleaned
    assert summary["references"] == []


def test_gcp_self_link_reference():
    net = "projects/p/global/networks/main"
    imports = [("google_compute_network", "main", net)]
    text = (
        'resource "google_compute_subnetwork" "app" {\n'
        f'  network = "https://www.googleapis.com/compute/v1/{net}"\n'
        "}\n"
    )
    cleaned, _ = c.clean(text, imports, rules={})
    assert "network = google_compute_network.main.self_link" in cleaned


def test_labels_are_left_alone():
    imports = [("google_compute_network", "main", "main")]
    text = 'resource "google_x" "y" {\n  labels = {\n    net = "main"\n  }\n}\n'
    cleaned, summary = c.clean(text, imports, rules={})
    assert 'net = "main"' in cleaned and not summary["references"]


def test_main_in_place(tmp_path, fixtures):
    gen = tmp_path / "generated.tf"
    gen.write_text((fixtures / "aws/generated.tf").read_text())
    (tmp_path / "imports.tf").write_text((fixtures / "aws/imports.tf").read_text())
    assert c.main([str(gen)]) == 0
    assert gen.read_text() == (fixtures / "aws/cleaned.tf").read_text()


# --- regressions from review -------------------------------------------------


def wrap(body, tf_type="aws_x", name="y"):
    return f'resource "{tf_type}" "{name}" {{\n{body}}}\n'


def test_nulls_kept_inside_attribute_objects_but_dropped_in_blocks():
    text = wrap(
        "  ingress = [{\n    description = null\n  }]\n"
        "  root_block_device {\n    kms_key_id = null\n  }\n"
        "  top = null\n"
    )
    cleaned, summary = c.clean(text, [], rules={})
    assert "description = null" in cleaned
    assert "kms_key_id" not in cleaned and "top" not in cleaned
    assert summary["removed_null"] == 2


def test_name_style_ids_are_candidates_not_replacements():
    imports = [("aws_iam_user", "admin", "admin")]
    cleaned, summary = c.clean(wrap('  username = "admin"\n'), imports, rules={})
    assert 'username = "admin"' in cleaned
    assert summary["candidates"] == ['aws_x.y.username: "admin" may be aws_iam_user.admin.id']


def test_ref_attrs_used_for_non_id_import_ids():
    refs = c.reference_map(
        [("aws_db_instance", "orders", "orders-db")], {"aws_db_instance": "identifier"}
    )
    assert refs["orders-db"][1] == "aws_db_instance.orders.identifier"
    rules = c.load_rules()
    assert rules["_ref_attrs"]["aws_db_instance"] == "identifier"


def test_map_keys_are_never_rewritten():
    imports = [("aws_vpc", "main", "vpc-0abc1234")]
    text = wrap('  settings = {\n    "vpc-0abc1234" = "vpc-0abc1234"\n  }\n')
    cleaned, _ = c.clean(text, imports, rules={})
    assert '"vpc-0abc1234" = aws_vpc.main.id' in cleaned


def test_braces_in_strings_do_not_break_nesting():
    imports = [("aws_vpc", "main", "vpc-0abc1234")]
    text = wrap('  option = "weird { brace"\n  vpc_id = "vpc-0abc1234"\n  gone = null\n')
    cleaned, summary = c.clean(text, imports, rules={})
    assert summary["references"] == ["aws_x.y.vpc_id -> aws_vpc.main.id"]
    assert "gone" not in cleaned


def test_heredoc_markers_with_digits():
    imports = [("aws_vpc", "main", "vpc-0abc1234")]
    text = wrap('  user_data = <<-EOT2\n    echo "vpc-0abc1234"\n  EOT2\n')
    cleaned, summary = c.clean(text, imports, rules={})
    assert 'echo "vpc-0abc1234"' in cleaned and not summary["references"]


# --- validate -json diagnostics (fixtures from a live S3 import, scrubbed) --------


def s3_run(fixtures):
    diags = c.load_diagnostics(fixtures / "aws/s3/validate.json")
    text = (fixtures / "aws/s3/generated.tf").read_text()
    return c.clean(text, [], rules={}, diagnostics=diags, filename="generated.tf")


def test_diagnostics_golden(fixtures):
    cleaned, _ = s3_run(fixtures)
    assert cleaned == (fixtures / "aws/s3/cleaned.tf").read_text()


def test_diagnostics_summary(fixtures):
    _, summary = s3_run(fixtures)
    removed = {r.split(" ")[0].rsplit(".", 1)[1] for r in summary["removed_by_diagnostics"]}
    assert removed == {
        "arn",
        "bucket_domain_name",
        "bucket_prefix",
        "bucket_region",
        "bucket_regional_domain_name",
        "hosted_zone_id",
        "id",
        "tags_all",
    }
    # bucket/bucket_prefix was resolved by dropping the empty bucket_prefix
    assert summary["conflicts"] == []
    assert len(summary["deprecated"]) == 3
    assert summary["unhandled"] == []


def test_multiline_attribute_removed_whole(fixtures):
    cleaned, _ = s3_run(fixtures)
    assert "tags_all" not in cleaned
    assert cleaned.count("purpose = ") == 1


def diag(summary, line, detail="", filename="generated.tf", text=None):
    """A validate -json diagnostic; with `text`, include the snippet real output carries."""
    d = {
        "severity": "error",
        "summary": summary,
        "detail": detail,
        "range": {"filename": filename, "start": {"line": line}},
    }
    if text is not None:
        d["snippet"] = {"code": text.splitlines()[line - 1], "start_line": line}
    return d


def test_unresolved_conflict_reported_and_kept():
    text = wrap('  a = "x"\n  b = "y"\n')
    diags = [
        diag(c.CONFLICT_SUMMARY, 2, '"a": conflicts with b'),
        diag(c.CONFLICT_SUMMARY, 3, '"b": conflicts with a'),
    ]
    cleaned, summary = c.clean(text, [], rules={}, diagnostics=diags)
    assert 'a = "x"' in cleaned and 'b = "y"' in cleaned
    assert summary["conflicts"] == ["aws_x.y: a conflicts with b", "aws_x.y: b conflicts with a"]


def test_other_files_and_unknown_diagnostics_are_reported():
    text = wrap('  a = "x"\n')
    diags = [
        diag("Value for unconfigurable attribute", 2, filename="main.tf"),
        diag("Missing required argument", 2),
    ]
    cleaned, summary = c.clean(text, [], rules={}, diagnostics=diags)
    assert 'a = "x"' in cleaned
    assert len(summary["unhandled"]) == 2


def test_heredoc_attribute_removed_whole():
    text = wrap('  policy = <<EOT\n{"a": 1}\nEOT\n  keep = 1\n')
    diags = [diag("Argument is computed", 2, text=text)]
    cleaned, _ = c.clean(text, [], rules={}, diagnostics=diags)
    assert "policy" not in cleaned and '"a": 1' not in cleaned and "keep = 1" in cleaned


def test_load_diagnostics_rejects_non_json(tmp_path):
    bad = tmp_path / "v.json"
    bad.write_text("Error: Inconsistent dependency lock file\n")
    with pytest.raises(SystemExit):
        c.load_diagnostics(bad)


def test_main_with_diagnostics(tmp_path, fixtures):
    gen = tmp_path / "generated.tf"
    gen.write_text((fixtures / "aws/s3/generated.tf").read_text())
    args = [str(gen), "--diagnostics", str(fixtures / "aws/s3/validate.json")]
    assert c.main(args) == 0
    assert gen.read_text() == (fixtures / "aws/s3/cleaned.tf").read_text()


# --- regressions from the branch review ---------------------------------------


def test_rerun_with_stale_diagnostics_removes_nothing(fixtures):
    # Re-running cleanup with the same validate.json deleted bucket, force_destroy and tags.
    diags = c.load_diagnostics(fixtures / "aws/s3/validate.json")
    first, _ = s3_run(fixtures)
    second, summary = c.clean(first, [], rules={}, diagnostics=diags, filename="generated.tf")
    assert second == first
    assert summary["removed_by_diagnostics"] == []
    assert summary["stale"]


def test_without_snippet_named_diagnostics_must_match_the_line():
    text = wrap('  arn = "x"\n  bucket = "b"\n')
    stale = diag(
        "Value for unconfigurable attribute",
        3,
        'Can\'t configure a value for "arn": its value will be decided',
    )
    cleaned, summary = c.clean(text, [], rules={}, diagnostics=[stale])
    assert 'bucket = "b"' in cleaned and summary["stale"]
    unnamed = diag("Invalid or unknown key", 2)
    cleaned, summary = c.clean(text, [], rules={}, diagnostics=[unnamed])
    assert 'arn = "x"' in cleaned and summary["stale"]


def test_dotted_conflicts_resolve_within_their_block():
    text = wrap('  one {\n    a = "x"\n    b = ""\n  }\n  two {\n    a = "y"\n    b = "z"\n  }\n')
    diags = [
        diag(c.CONFLICT_SUMMARY, 3, '"one.0.a": conflicts with one.0.b', text=text),
        diag(c.CONFLICT_SUMMARY, 4, '"one.0.b": conflicts with one.0.a', text=text),
        diag(c.CONFLICT_SUMMARY, 7, '"two.0.a": conflicts with two.0.b', text=text),
        diag(c.CONFLICT_SUMMARY, 8, '"two.0.b": conflicts with two.0.a', text=text),
    ]
    cleaned, summary = c.clean(text, [], rules={}, diagnostics=diags)
    assert 'b = ""' not in cleaned and 'b = "z"' in cleaned
    # only block `two` is still in conflict; block one's `b` removal must not resolve it
    assert summary["conflicts"] == ["aws_x.y: a conflicts with b", "aws_x.y: b conflicts with a"]


def test_both_sides_empty_conflict_drops_both():
    text = wrap('  a = ""\n  b = null\n')
    diags = [
        diag(c.CONFLICT_SUMMARY, 2, '"a": conflicts with b', text=text),
        diag(c.CONFLICT_SUMMARY, 3, '"b": conflicts with a', text=text),
    ]
    cleaned, summary = c.clean(text, [], rules={}, diagnostics=diags)
    assert "a =" not in cleaned and "b =" not in cleaned and summary["conflicts"] == []


def test_span_follows_parentheses_and_heredocs():
    text = wrap(
        "  policy = jsonencode(\n    {\n      a = 1\n    }\n  )\n"
        "  items = [<<EOT\n{ unbalanced\nEOT\n  ]\n"
        "  keep = 1\n"
    )
    diags = [
        diag("Argument is computed", 2, text=text),
        diag("Argument is computed", 7, text=text),
    ]
    cleaned, _ = c.clean(text, [], rules={}, diagnostics=diags)
    assert cleaned == wrap("  keep = 1\n")


def test_rangeless_diagnostics_are_unhandled():
    d = {"severity": "error", "summary": "Invalid provider configuration", "detail": "x"}
    _, summary = c.clean(wrap("  a = 1\n"), [], rules={}, diagnostics=[d])
    assert summary["unhandled"] == ["Invalid provider configuration: x"]


def test_summary_always_has_diagnostic_keys():
    _, summary = c.clean(wrap("  a = 1\n"), [], rules={})
    for key in ("removed_by_diagnostics", "conflicts", "deprecated", "stale", "unhandled"):
        assert summary[key] == []


# --- companion resources ------------------------------------------------------------

BUCKET = """resource "aws_s3_bucket" "logs" {
  bucket = "example-bucket"
  versioning {
    enabled    = false
    mfa_delete = false
  }
  server_side_encryption_configuration {
    rule {
      apply_server_side_encryption_by_default {
        sse_algorithm = "AES256"
      }
    }
  }
}

resource "aws_s3_bucket_versioning" "logs" {
  bucket = "example-bucket"
  versioning_configuration {
    status = "Disabled"
  }
}
"""


def test_companion_owns_the_inline_block_and_refers_to_the_bucket():
    imports = [
        ("aws_s3_bucket", "logs", "example-bucket"),
        ("aws_s3_bucket_versioning", "logs", "example-bucket"),
    ]
    cleaned, summary = c.clean(BUCKET, imports)
    assert "versioning {" not in cleaned
    assert "server_side_encryption_configuration {" in cleaned  # its companion is not imported
    assert summary["removed_by_rule"] == [
        "aws_s3_bucket.logs.versioning (managed by aws_s3_bucket_versioning)"
    ]
    assert "  bucket = aws_s3_bucket.logs.id\n  versioning_configuration" in cleaned
    assert 'bucket = "example-bucket"\n  server_side' in cleaned  # the bucket keeps its name
    assert summary["candidates"] == []


def test_inline_blocks_stay_without_companions():
    cleaned, summary = c.clean(BUCKET, [("aws_s3_bucket", "logs", "example-bucket")])
    assert "versioning {" in cleaned and summary["removed_by_rule"] == []


# --- region equal to the provider's ---------------------------------------------------

REGIONAL = """resource "aws_sqs_queue" "jobs" {
  name   = "jobs"
  region = "eu-west-1"
  tags = {
    region = "eu-west-1"
  }
}

resource "aws_sqs_queue" "dr" {
  name   = "dr"
  region = "us-east-1"
}
"""


def test_region_equal_to_provider_is_dropped():
    cleaned, summary = c.clean(REGIONAL, [], region="eu-west-1")
    assert 'name   = "jobs"\n  tags' in cleaned  # dropped at top level
    assert '    region = "eu-west-1"' in cleaned  # a tag is not the argument
    assert 'region = "us-east-1"' in cleaned  # another region is deliberate
    assert summary["removed_by_rule"] == ["aws_sqs_queue.jobs.region (provider default)"]


def test_region_kept_without_provider_region():
    cleaned, _ = c.clean(REGIONAL, [])
    assert cleaned.count("region =") == 3


@pytest.mark.parametrize(
    ("providers", "expected"),
    [
        ('provider "aws" {\n  region = "eu-west-1"\n}\n', "eu-west-1"),
        ('provider "aws" {\n  region = var.region\n}\n', None),
        (
            'provider "aws" {\n  region = "eu-west-1"\n}\n'
            'provider "aws" {\n  alias  = "us"\n  region = "us-east-1"\n}\n',
            "eu-west-1",
        ),
        ("", None),
    ],
)
def test_provider_region_detection(tmp_path, providers, expected):
    (tmp_path / "providers.tf").write_text(providers)
    (tmp_path / "generated.tf").write_text('provider "aws" {\n  region = "x"\n}\n')
    assert c.provider_region(tmp_path, skip="generated.tf") == expected


def test_main_reads_provider_region(tmp_path, capsys):
    (tmp_path / "providers.tf").write_text('provider "aws" {\n  region = "eu-west-1"\n}\n')
    gen = tmp_path / "generated.tf"
    gen.write_text(REGIONAL)
    c.main([str(gen)])
    assert gen.read_text().count("region =") == 2


def test_imported_rules_take_over_inline_security_group_rules():
    text = """resource "aws_security_group" "web" {
  name = "web"
  ingress = [{
    cidr_blocks = ["0.0.0.0/0"]
    from_port   = 443
    protocol    = "tcp"
    to_port     = 443
  }]
  egress = []
  vpc_id = "vpc-0123456789abcdef0"
}

resource "aws_vpc_security_group_ingress_rule" "web_ingress_tcp_443" {
  security_group_id = "sg-0123456789abcdef0"
}
"""
    imports = [
        ("aws_security_group", "web", "sg-0123456789abcdef0"),
        ("aws_vpc_security_group_ingress_rule", "web_ingress_tcp_443", "sgr-00000000000000001"),
    ]
    cleaned, summary = c.clean(text, imports)
    assert "ingress = [" not in cleaned
    assert "egress = []" in cleaned  # no egress rule imported, keep what was generated
    assert "security_group_id = aws_security_group.web.id" in cleaned
    assert summary["removed_by_rule"] == [
        "aws_security_group.web.ingress (managed by aws_vpc_security_group_ingress_rule)"
    ]


def test_role_policies_refer_to_the_role_by_name():
    text = """resource "aws_iam_role_policy_attachment" "app" {
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
  role       = "app-role"
}
"""
    imports = [
        ("aws_iam_role", "app", "app-role"),
        (
            "aws_iam_role_policy_attachment",
            "app",
            "app-role/arn:aws:iam::aws:policy/ReadOnlyAccess",
        ),
    ]
    cleaned, _ = c.clean(text, imports)
    assert "role       = aws_iam_role.app.name" in cleaned


# --- regressions from the companion/children review ------------------------------------


def test_drop_replaced_skips_heredoc_bodies():
    text = """resource "aws_iam_role" "r" {
  description = <<-EOT
  inline_policy {
  EOT
  name = "r"
  inline_policy {
    name = "p"
  }
  path = "/"
}

resource "aws_iam_role_policy" "r_p" {
  role = "r"
}
"""
    imports = [("aws_iam_role", "r", "r"), ("aws_iam_role_policy", "r_p", "r:p")]
    cleaned, summary = c.clean(text, imports)
    assert '  name = "r"\n  path = "/"\n}' in cleaned
    assert "  inline_policy {\n  EOT" in cleaned  # heredoc text untouched
    assert summary["removed_by_rule"] == [
        "aws_iam_role.r.inline_policy (managed by aws_iam_role_policy)"
    ]


def test_drop_replaced_ignores_blocks_after_a_resource():
    text = 'resource "aws_s3_bucket" "b" {\n  bucket = "b"\n}\n\nlocals {\n  versioning = "on"\n}\n'
    imports = [("aws_s3_bucket", "b", "b"), ("aws_s3_bucket_versioning", "b", "b")]
    cleaned, summary = c.clean(text, imports)
    assert 'versioning = "on"' in cleaned and summary["removed_by_rule"] == []


def test_inline_rules_dropped_only_for_groups_with_imported_rules():
    text = """resource "aws_security_group" "a" {
  ingress = []
}

resource "aws_security_group" "b" {
  ingress = []
}

resource "aws_vpc_security_group_ingress_rule" "a_https" {
  security_group_id = "sg-0000000000000000a"
}
"""
    imports = [
        ("aws_security_group", "a", "sg-0000000000000000a"),
        ("aws_security_group", "b", "sg-0000000000000000b"),
        ("aws_vpc_security_group_ingress_rule", "a_https", "sgr-00000000000000001"),
    ]
    cleaned, summary = c.clean(text, imports)
    assert cleaned.count("ingress = []") == 1
    assert summary["removed_by_rule"] == [
        "aws_security_group.a.ingress (managed by aws_vpc_security_group_ingress_rule)"
    ]


def test_ref_from_prefers_the_parent_type_over_same_named_resources():
    text = """resource "aws_iam_role_policy_attachment" "prod" {
  role = "prod"
}

resource "aws_s3_bucket_versioning" "prod" {
  bucket = "prod"
}
"""
    imports = [
        ("aws_ecs_cluster", "prod", "prod"),
        ("aws_iam_role", "prod", "prod"),
        ("aws_s3_bucket", "prod", "prod"),
        ("aws_iam_role_policy_attachment", "prod", "prod/arn:aws:iam::aws:policy/ReadOnlyAccess"),
        ("aws_s3_bucket_versioning", "prod", "prod"),
    ]
    cleaned, summary = c.clean(text, imports)
    assert "role = aws_iam_role.prod.name" in cleaned
    assert "bucket = aws_s3_bucket.prod.id" in cleaned
    assert summary["candidates"] == []


def test_deprecated_omits_blocks_removed_for_companions():
    text = 'resource "aws_s3_bucket" "b" {\n  bucket = "b"\n  versioning {\n'
    text += "    enabled = false\n  }\n}\n"
    text += '\nresource "aws_s3_bucket_versioning" "b" {\n  bucket = "b"\n}\n'
    imports = [("aws_s3_bucket", "b", "b"), ("aws_s3_bucket_versioning", "b", "b")]
    deprecated = diag(
        "Argument is deprecated",
        3,
        "versioning is deprecated. Use the aws_s3_bucket_versioning resource instead.",
        text=text,
    )
    deprecated["severity"] = "warning"
    _, summary = c.clean(text, imports, diagnostics=[deprecated])
    assert summary["deprecated"] == []
    assert summary["removed_by_rule"] == [
        "aws_s3_bucket.b.versioning (managed by aws_s3_bucket_versioning)"
    ]


def test_provider_region_ignores_nested_attributes(tmp_path):
    (tmp_path / "providers.tf").write_text(
        'provider "aws" {\n  region = "eu-west-1"\n  default_tags {\n'
        '    tags = {\n      region = "emea"\n      alias  = "x"\n    }\n  }\n}\n'
    )
    assert c.provider_region(tmp_path) == "eu-west-1"


# --- VPC config -----------------------------------------------------------------------


def res(rtype, body):
    return f'resource "{rtype}" "a" {{\n{body}}}\n'


def test_vpc_golden(fixtures):
    """A scrubbed live run of scripts/e2e-vpc.sh (full profile) that planned clean."""
    d = fixtures / "aws/vpc"
    cleaned, summary = c.clean(
        (d / "generated.tf").read_text(),
        parse_import_blocks((d / "imports.tf").read_text()),
        diagnostics=c.load_diagnostics(d / "validate.json"),
        region="eu-west-1",
    )
    assert cleaned == (d / "cleaned.tf").read_text()
    assert (summary["conflicts"], summary["stale"]) == ([], [])


def test_ids_shared_with_the_vpc_refer_to_the_vpc():
    # both types are imported by VPC ID and sort before or after aws_vpc
    vpc = "vpc-0123456789abcdef0"
    imports = [
        ("aws_default_route_table", "a", vpc),
        ("aws_vpc", "a", vpc),
        ("aws_vpc_dhcp_options_association", "a", vpc),
    ]
    text = res("aws_subnet", f'  vpc_id = "{vpc}"\n')
    assert "vpc_id = aws_vpc.a.id" in c.clean(text, imports)[0]
    assert f'"{vpc}"' in c.clean(text, [i for i in imports if i[0] != "aws_vpc"])[0]


def test_rejected_empty_value_is_dropped():
    text = wrap('  a = ""\n  b = 0\n  keep = "x"\n')
    diags = [
        {**diag('"" is not a valid CIDR block: ', 2, text=text), "severity": "error"},
        {**diag("b must not be zero, got 0", 3, text=text), "severity": "error"},
        {**diag("keep is odd", 4, text=text), "severity": "error"},
    ]
    cleaned, summary = c.clean(text, [], rules={}, diagnostics=diags)
    assert cleaned == wrap('  keep = "x"\n')
    assert len(summary["removed_by_diagnostics"]) == 2
    assert summary["unhandled"] == ["aws_x.y line 4: keep is odd"]


def test_warning_on_an_empty_value_changes_nothing():
    text = wrap('  a = ""\n')
    diags = [{**diag("a is odd", 2, text=text), "severity": "warning"}]
    assert c.clean(text, [], rules={}, diagnostics=diags)[0] == text


def test_redundant_side_of_a_conflict_is_dropped():
    body = '  availability_zone = "eu-west-1a"\n  availability_zone_id = "euw1-az1"\n'
    text = res("aws_subnet", body)
    detail = '"{}": conflicts with {}'
    one, two = "availability_zone", "availability_zone_id"
    diags = [
        diag(c.CONFLICT_SUMMARY, 2, detail.format(one, two), text=text),
        diag(c.CONFLICT_SUMMARY, 3, detail.format(two, one), text=text),
    ]
    cleaned, summary = c.clean(text, [], diagnostics=diags)
    assert cleaned == res("aws_subnet", '  availability_zone = "eu-west-1a"\n')
    assert (summary["conflicts"], summary["unhandled"]) == ([], [])
    assert summary["removed_by_rule"] == ["aws_subnet.a.availability_zone_id (redundant)"]


def test_redundant_attribute_stays_when_it_is_the_only_one():
    text = res("aws_subnet", '  availability_zone_id = "euw1-az1"\n')
    assert c.clean(text, [])[0] == text


def test_empty_route_fields_become_null():
    route = '  route = [{{\n    cidr_block = "0.0.0.0/0"\n    ipv6_cidr_block = {}\n  }}]\n'
    text = res("aws_route_table", route.format('""'))
    assert c.clean(text, [])[0] == res("aws_route_table", route.format("null"))


def test_empty_acl_rule_fields_are_dropped_in_blocks_and_null_in_lists():
    rule = '    cidr_block = "0.0.0.0/0"\n    ipv6_cidr_block = ""\n'
    block = res("aws_default_network_acl", f"  ingress {{\n{rule}  }}\n")
    assert c.clean(block, [])[0] == res(
        "aws_default_network_acl", '  ingress {\n    cidr_block = "0.0.0.0/0"\n  }\n'
    )
    listed = res("aws_network_acl", f"  ingress = [{{\n{rule}  }}]\n")
    assert c.clean(listed, [])[0] == listed.replace('""', "null")


def test_rejected_empty_value_with_stale_diagnostics_removes_nothing():
    text = wrap('  a = ""\n  keep = false\n')
    diags = [diag('"" is not a valid CIDR block: ', 2, text=text)]
    once, _ = c.clean(text, [], rules={}, diagnostics=diags)
    assert once == wrap("  keep = false\n")
    # line 2 is now `keep`, which is also an empty value
    twice, summary = c.clean(once, [], rules={}, diagnostics=diags)
    assert twice == once
    assert summary["removed_by_diagnostics"] == []


def test_blank_attribute_does_not_make_another_redundant():
    text = res("aws_subnet", '  availability_zone = ""\n  availability_zone_id = "euw1-az1"\n')
    assert 'availability_zone_id = "euw1-az1"' in c.clean(text, [])[0]


def test_empty_values_nested_deeper_in_a_list_become_null():
    rules = {"_null_empty": {"aws_x": ["route"]}}
    text = wrap('  route = [{\n    target = {\n      id = ""\n    }\n  }]\n  id = ""\n')
    cleaned = c.clean(text, [], rules=rules)[0]
    assert cleaned == text.replace('      id = ""', "      id = null")
