import argparse

import pytest
from tfimport import backend as b


def test_detect_s3(fixtures):
    info = b.detect(fixtures / "backend/s3")
    assert info["backend"] == "s3"
    assert info["backend_declared"] is True
    assert info["required_providers"]["aws"] == {"source": "hashicorp/aws", "version": "~> 6.0"}
    assert info["required_providers"]["random"] == {"source": "hashicorp/random"}
    assert info["resources"] == ["aws_vpc.main"]
    assert info["import_targets"] == ["aws_subnet.private_a"]


def test_detect_cloud(fixtures):
    assert b.detect(fixtures / "backend/cloud")["backend"] == "cloud"


def test_detect_empty_defaults_to_local(fixtures):
    info = b.detect(fixtures / "backend/empty")
    assert info["backend"] == "local"
    assert info["backend_declared"] is False
    assert info["tf_files"] == []


def test_parse_provider_arg():
    assert b.parse_provider_arg("aws=hashicorp/aws:~>6.0") == ("aws", ("hashicorp/aws", "~> 6.0"))
    with pytest.raises(argparse.ArgumentTypeError):
        b.parse_provider_arg("aws")


def test_scaffold_writes_once(tmp_path):
    providers = {"google": ("hashicorp/google", "~> 7.0")}
    written = b.scaffold(tmp_path, providers)
    assert written == tmp_path / "terraform.tf"
    text = written.read_text()
    assert 'required_version = ">= 1.5.0"' in text
    assert 'source  = "hashicorp/google"' in text
    assert b.scaffold(tmp_path, providers) is None


def test_scaffold_keeps_existing(fixtures):
    assert b.scaffold(fixtures / "backend/s3", {"aws": ("hashicorp/aws", "~> 6.0")}) is None


# --- regressions from review -------------------------------------------------


def test_provider_arg_rejects_shell_mangled_values():
    # Unquoted `~>6.0` became `:/Users/<home>` after tilde expansion + redirect.
    for bad in ["aws=hashicorp/aws:/Users/someone", "aws=hashicorp/aws:", "aws=aws:~> 6.0"]:
        with pytest.raises(argparse.ArgumentTypeError):
            b.parse_provider_arg(bad)
    assert b.parse_provider_arg("aws=hashicorp/aws:>=5.0,<7.0") == (
        "aws",
        ("hashicorp/aws", ">= 5.0, < 7.0"),
    )


def test_legacy_required_providers_and_moved_blocks(tmp_path):
    (tmp_path / "versions.tf").write_text(
        'terraform {\n  required_providers {\n    aws = "~> 3.0"\n  }\n}\n\n'
        "moved {\n  from = aws_vpc.a\n  to   = aws_vpc.b\n}\n"
    )
    info = b.detect(tmp_path)
    assert info["required_providers"] == {"aws": {"version": "~> 3.0"}}
    assert info["import_targets"] == []
    assert b.scaffold(tmp_path, {"aws": ("hashicorp/aws", "~> 6.0")}) is None


@pytest.mark.parametrize("index", ["", "[0]", '["a"]', '["a]b"]', r'["c\"d"]', '["e$${f}"]'])
def test_import_targets_with_any_index(index):
    # addresses as `terraform show -json` prints them
    text = f'import {{\n  to = module.m{index}.aws_vpc.this{index}\n  id = "vpc-1"\n}}\n'
    assert b.iter_import_blocks(text) == [(f"module.m{index}.", "aws_vpc", f"this{index}", "vpc-1")]
