"""Discover cloud resources with read-only CLI calls and normalize them.

Normalized record (one per resource):
    {"cloud", "native_type", "id", "name", "region", "tags", "attributes"}

Usage:
    python3 -m tfimport.discover aws --region eu-west-1 --tag env=prod -o .tmp/inventory.json
    python3 -m tfimport.discover gcp --scope projects/my-proj -o .tmp/inventory.json
    python3 -m tfimport.discover azure --resource-group my-rg -o .tmp/inventory.json
    python3 -m tfimport.discover generic --input resources.csv -o .tmp/inventory.json
    # Parse a saved CLI output instead of calling the CLI:
    python3 -m tfimport.discover aws --input aws-output.json
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

Runner = Callable[[Sequence[str]], str]
Record = dict[str, Any]

# ARN resources without a "type/" or "type:" prefix.
AWS_DEFAULT_TYPES = {"s3": "bucket", "sqs": "queue", "sns": "topic"}


def run_cli(cmd: Sequence[str]) -> str:
    """Run a read-only CLI command and return stdout."""
    proc = subprocess.run(list(cmd), capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    return proc.stdout


def make_record(
    cloud: str,
    native_type: str,
    rid: str,
    name: str,
    region: str = "",
    tags: dict[str, str] | None = None,
    attributes: dict[str, Any] | None = None,
) -> Record:
    return {
        "cloud": cloud,
        "native_type": native_type,
        "id": rid,
        "name": name,
        "region": region,
        "tags": tags or {},
        "attributes": attributes or {},
    }


# --------------------------------------------------------------------------- AWS


def parse_arn(arn: str) -> dict[str, str]:
    """Split an ARN into service, region, account, resource type and resource id."""
    parts = arn.split(":", 5)
    if len(parts) != 6 or parts[0] != "arn":
        raise ValueError(f"not an ARN: {arn}")
    _, partition, service, region, account, resource = parts
    slash, colon = resource.find("/"), resource.find(":")
    seps = [i for i in (slash, colon) if i != -1]
    if service == "sns" and colon != -1:
        rtype, rid = "subscription", resource
    elif seps:
        cut = min(seps)
        rtype, rid = resource[:cut], resource[cut + 1 :]
    else:
        rtype, rid = AWS_DEFAULT_TYPES.get(service, resource), resource
    if service == "logs" and rid.endswith(":*"):
        rid = rid[:-2]
    return {
        "partition": partition,
        "service": service,
        "region": region,
        "account": account,
        "type": rtype,
        "id": rid,
    }


def aws_native_type(service: str, rtype: str, rid: str) -> str:
    """`service:type`, with sub-types where one ARN type covers different TF resources."""
    native = f"{service}:{rtype}"
    if native == "elasticloadbalancing:loadbalancer" and "/" not in rid:
        return native + "/classic"  # classic ELB: loadbalancer/<name>
    if native == "lambda:function" and ":" in rid:
        return "lambda:function-version"  # function:<name>:<version or alias>
    if native == "dynamodb:table" and "/" in rid:
        return f"dynamodb:table/{rid.split('/')[1]}"  # table/<t>/stream/..., /index/...
    return native


def _aws_record(arn: str, tags: dict[str, str], region: str = "") -> Record:
    p = parse_arn(arn)
    segments = p["id"].split("/")
    leaf = segments[-1]
    # ELB ARNs end in <name>/<hash>: name the resource after <name>, not the hash.
    label = segments[-2] if p["service"] == "elasticloadbalancing" and len(segments) > 1 else leaf
    domain = "amazonaws.com.cn" if p["partition"] == "aws-cn" else "amazonaws.com"
    return make_record(
        "aws",
        aws_native_type(p["service"], p["type"], p["id"]),
        p["id"],
        tags.get("Name") or label,
        p["region"] or region,
        tags,
        {
            "arn": arn,
            "account": p["account"],
            "partition": p["partition"],
            "domain": domain,
            "leaf": leaf,
        },
    )


def parse_aws(data: dict[str, Any]) -> list[Record]:
    """Parse `resourcegroupstaggingapi get-resources` or `resource-explorer-2 search` JSON."""
    records: list[Record] = []
    for item in data.get("ResourceTagMappingList", []):
        tags = {t["Key"]: t["Value"] for t in item.get("Tags", [])}
        records.append(_aws_record(item["ResourceARN"], tags))
    for item in data.get("Resources", []):
        tags: dict[str, str] = {}
        for prop in item.get("Properties", []):
            if prop.get("Name") == "tags":
                tags = {t["Key"]: t["Value"] for t in prop.get("Data", [])}
        records.append(_aws_record(item["Arn"], tags, item.get("Region", "")))
    return records


def aws_command(
    region: str | None, tags: Sequence[str], source: str, query: str | None
) -> list[str]:
    if source == "resource-explorer":
        cmd = ["aws", "resource-explorer-2", "search", "--query-string", query or "*"]
    else:
        cmd = ["aws", "resourcegroupstaggingapi", "get-resources"]
        # One --tag-filters flag with one structure per key: the CLI keeps only the
        # last flag when repeated. Keys are ANDed, values of one key ORed.
        values: dict[str, list[str]] = {}
        for tag in tags:
            key, _, value = tag.partition("=")
            values.setdefault(key, [])
            if value:
                values[key].append(value)
        if values:
            cmd.append("--tag-filters")
            for key, vals in values.items():
                cmd.append(f"Key={key},Values={','.join(vals)}" if vals else f"Key={key}")
    if region:
        cmd += ["--region", region]
    return cmd + ["--output", "json"]


def _rule_label(rule: dict[str, Any]) -> str:
    proto = str(rule.get("IpProtocol", "-1"))
    if proto == "-1":
        return "all"
    lo, hi = rule.get("FromPort"), rule.get("ToPort")
    ports = "" if lo in (None, -1) else (f"-{lo}" if lo == hi else f"-{lo}-{hi}")
    return f"{proto}{ports}"


# EC2 accepts at most 200 values per filter.
EC2_FILTER_CHUNK = 200

# native type -> (describe command, filter name, response key, ID key)
EC2_DESCRIBE = {
    "ec2:network-acl": (
        "describe-network-acls", "network-acl-id", "NetworkAcls", "NetworkAclId",
    ),
    "ec2:route-table": (
        "describe-route-tables", "route-table-id", "RouteTables", "RouteTableId",
    ),
    "ec2:security-group": (
        "describe-security-groups", "group-id", "SecurityGroups", "GroupId",
    ),
    "ec2:subnet": ("describe-subnets", "subnet-id", "Subnets", "SubnetId"),
    "ec2:vpc": ("describe-vpcs", "vpc-id", "Vpcs", "VpcId"),
    "ec2:vpc-flow-log": ("describe-flow-logs", "flow-log-id", "FlowLogs", "FlowLogId"),
    "ec2:internet-gateway": (
        "describe-internet-gateways", "internet-gateway-id", "InternetGateways",
        "InternetGatewayId",
    ),
    # no ID filter exists, and --egress-only-internet-gateway-ids fails on a deleted one
    "ec2:egress-only-internet-gateway": (
        "describe-egress-only-internet-gateways", None, "EgressOnlyInternetGateways",
        "EgressOnlyInternetGatewayId",
    ),
}  # fmt: skip

# Looked up only for `attributes.match`: a failure does not affect types or children.
MATCH_ONLY = {"ec2:vpc-flow-log", "ec2:internet-gateway", "ec2:egress-only-internet-gateway"}

# native type -> {Terraform attribute: key in the describe output}
MATCH_KEYS = {
    "ec2:network-acl": {"vpc_id": "VpcId"},
    "ec2:route-table": {"vpc_id": "VpcId"},
    "ec2:security-group": {"vpc_id": "VpcId", "name": "GroupName"},
    "ec2:subnet": {
        "vpc_id": "VpcId",
        "cidr_block": "CidrBlock",
        "availability_zone": "AvailabilityZone",
    },
    "ec2:vpc": {"cidr_block": "CidrBlock"},
}


def _match_values(native: str, item: dict[str, Any]) -> dict[str, str]:
    """Live values that identify a resource, by Terraform attribute name (for `match`)."""
    values = {attr: item.get(key) for attr, key in MATCH_KEYS.get(native, {}).items()}
    if native in ("ec2:internet-gateway", "ec2:egress-only-internet-gateway"):
        values["vpc_id"] = next((a.get("VpcId") for a in item.get("Attachments", [])), None)
    elif native == "ec2:vpc-flow-log":
        resource = item.get("ResourceId", "")
        for prefix, attr in (("vpc-", "vpc_id"), ("subnet-", "subnet_id"), ("eni-", "eni_id")):
            if resource.startswith(prefix):
                values[attr] = resource
    return {k: v for k, v in values.items() if v}


def _describe_command(native: str, region: str, ids: Sequence[str]) -> list[str]:
    command, filter_name, _, _ = EC2_DESCRIBE[native]
    cmd = ["aws", "ec2", command]
    if filter_name:
        flag = "--filter" if native == "ec2:vpc-flow-log" else "--filters"
        cmd += [flag, f"Name={filter_name},Values={','.join(ids)}"]
    return cmd + (["--region", region] if region else []) + ["--output", "json"]


def _chunks(ids: Sequence[str]) -> list[list[str]]:
    ordered = sorted(ids)
    return [ordered[n : n + EC2_FILTER_CHUNK] for n in range(0, len(ordered), EC2_FILTER_CHUNK)]


def _json_or_warn(runner: Runner, cmd: list[str], warnings: list[str]) -> dict[str, Any]:
    """Run a child-listing call; on failure warn and carry on (the parent is still listed)."""
    try:
        return json.loads(runner(cmd) or "{}")
    except (RuntimeError, json.JSONDecodeError) as exc:
        first = str(exc).strip().splitlines()
        warnings.append(f"{' '.join(cmd[:3])} failed: {first[-1] if first else exc}")
        return {}


# AWS-managed role paths: their policies are not the account's to manage.
AWS_MANAGED_ROLE_PATHS = ("/aws-service-role/", "/aws-reserved/")


def _tags_match(tags: dict[str, str], filters: Sequence[str]) -> bool:
    """Same semantics as the tagging API filter: keys ANDed, values of one key ORed."""
    wanted: dict[str, set[str]] = {}
    for f in filters:
        key, _, value = f.partition("=")
        wanted.setdefault(key, set())
        wanted[key].update(v for v in value.split(",") if v)
    return all(k in tags and (not vals or tags[k] in vals) for k, vals in wanted.items())


def aws_iam_policies(
    tag_filters: Sequence[str], runner: Runner, warnings: list[str] | None = None
) -> list[Record]:
    """Customer-managed IAM policies: the tagging API lists them in us-east-1 only.

    With tag filters, only matching policies are kept (one `list-policy-tags` call each).
    """
    warnings = [] if warnings is None else warnings
    cmd = ["aws", "iam", "list-policies", "--scope", "Local", "--output", "json"]
    records = []
    for policy in _json_or_warn(runner, cmd, warnings).get("Policies", []):
        tags: dict[str, str] = {}
        if tag_filters:
            cmd = ["aws", "iam", "list-policy-tags", "--policy-arn", policy["Arn"]]
            listed = _json_or_warn(runner, [*cmd, "--output", "json"], warnings)
            tags = {t["Key"]: t["Value"] for t in listed.get("Tags", [])}
            if not _tags_match(tags, tag_filters):
                continue
        records.append(_aws_record(policy["Arn"], tags))
    return records


def aws_iam_roles(
    tag_filters: Sequence[str], runner: Runner, warnings: list[str] | None = None
) -> list[Record]:
    """IAM roles, which the tagging API does not list: `iam list-roles` + `list-role-tags`.

    With tag filters, only matching roles are kept (one `list-role-tags` call per role);
    service-linked and AWS-reserved roles are skipped.
    """
    warnings = [] if warnings is None else warnings
    roles = _json_or_warn(runner, ["aws", "iam", "list-roles", "--output", "json"], warnings)
    records = []
    for role in roles.get("Roles", []):
        if role.get("Path", "/").startswith(AWS_MANAGED_ROLE_PATHS):
            continue
        tags: dict[str, str] = {}
        if tag_filters:
            cmd = ["aws", "iam", "list-role-tags", "--role-name", role["RoleName"]]
            listed = _json_or_warn(runner, [*cmd, "--output", "json"], warnings)
            tags = {t["Key"]: t["Value"] for t in listed.get("Tags", [])}
            if not _tags_match(tags, tag_filters):
                continue
        records.append(_aws_record(role["Arn"], tags))
    return records


def aws_vpc_details(
    records: Sequence[Record],
    runner: Runner,
    warnings: list[str] | None = None,
    match_warnings: list[str] | None = None,
) -> tuple[list[Record], list[Record], list[Record]]:
    """Look up VPC resources with read-only `ec2 describe-*` calls.

    Returns (records, children, ghosts):
    - records: the input, with the defaults AWS creates in each VPC retyped, because they
      need their own Terraform types: `ec2:security-group/default`,
      `ec2:network-acl/default` and `ec2:route-table/main` (which also gets `vpc_id`,
      its import ID); `attributes.in_vpc` names the VPC each looked-up resource is in, and
      `attributes.match` holds the live values `tfimport.match` compares with existing config
    - children: explicit route table associations, and a VPC's DHCP options association
      when that option set is itself in `records`
    - ghosts: records EC2 does not know. The tagging API keeps listing deleted
      resources for a while, and some that were never created (a throttled create call)
    When a call fails, its records are kept unchanged. Failures of calls made only for
    `attributes.match` go to `match_warnings`.
    """
    warnings = [] if warnings is None else warnings
    match_warnings = [] if match_warnings is None else match_warnings
    groups: dict[tuple[str, str], list[str]] = {}
    for rec in records:
        if rec["native_type"] in EC2_DESCRIBE:
            groups.setdefault((rec["native_type"], rec["region"]), []).append(rec["id"])
    live: dict[tuple[str, str], dict[str, Any]] = {}
    unknown: set[tuple[str, str]] = set()  # (type, ID) whose call failed
    for (native, region), ids in sorted(groups.items()):
        _, filter_name, list_key, id_key = EC2_DESCRIBE[native]
        failures = match_warnings if native in MATCH_ONLY else warnings
        for chunk in _chunks(ids) if filter_name else [ids]:
            data = _json_or_warn(runner, _describe_command(native, region, chunk), failures)
            if list_key not in data:
                unknown.update((native, rid) for rid in chunk)
            live.update({(native, item[id_key]): item for item in data.get(list_key, [])})

    names = {r["id"]: r["name"] for r in records}
    option_sets = {r["id"] for r in records if r["native_type"] == "ec2:dhcp-options"}
    kept: list[Record] = []
    children: list[Record] = []
    ghosts: list[Record] = []
    for rec in records:
        native, rid = rec["native_type"], rec["id"]
        item = live.get((native, rid))
        if item is None:
            ghost = native in EC2_DESCRIBE and (native, rid) not in unknown
            (ghosts if ghost else kept).append(rec)
            continue

        def child(
            native_type: str, child_id: str, name: str, parent: Record = rec, **attrs: str
        ) -> Record:
            attrs["parent"] = parent["id"]
            return make_record(
                "aws", native_type, child_id, name, parent["region"], attributes=attrs
            )

        if values := _match_values(native, item):
            rec = {**rec, "attributes": {**rec["attributes"], "match": values}}
            if native != "ec2:vpc" and values.get("vpc_id"):
                rec["attributes"]["in_vpc"] = values["vpc_id"]
        is_default = item.get("IsDefault") or item.get("GroupName") == "default"
        if native in ("ec2:security-group", "ec2:network-acl") and is_default:
            rec = {**rec, "native_type": f"{native}/default"}
        elif native == "ec2:route-table":
            associations = item.get("Associations", [])
            if any(a.get("Main") for a in associations):
                attributes = {**rec["attributes"], "vpc_id": item["VpcId"]}
                rec = {**rec, "native_type": f"{native}/main", "attributes": attributes}
            for assoc in associations:
                target = assoc.get("SubnetId") or assoc.get("GatewayId")
                state = (assoc.get("AssociationState") or {}).get("State", "associated")
                if target and not assoc.get("Main") and state == "associated":
                    children.append(
                        child(f"{native}-association", f"{target}/{rid}", names.get(target, target))
                    )
        elif native == "ec2:vpc" and item.get("DhcpOptionsId") in option_sets:
            children.append(child("ec2:dhcp-options-association", rid, rec["name"]))
        kept.append(rec)
    return kept, children, ghosts


def aws_children(
    records: Sequence[Record], runner: Runner, warnings: list[str] | None = None
) -> list[Record]:
    """Child objects the tagging API does not list, via read-only describe/list calls.

    - security group rules (`ec2 describe-security-group-rules`), per region in chunks
    - IAM role managed-policy attachments and inline policies (`iam list-*-role-policies`),
      skipping service-linked roles, whose policies AWS manages
    A failing call (missing permission, deleted role) adds a warning and is skipped.
    Each child has `attributes.parent` = the parent record's `id`.
    """
    warnings = [] if warnings is None else warnings
    children: list[Record] = []
    groups: dict[str, dict[str, Record]] = {}
    for rec in records:
        if rec["native_type"] == "ec2:security-group":
            groups.setdefault(rec["region"], {})[rec["id"]] = rec
    for region, by_id in sorted(groups.items()):
        for chunk in _chunks(list(by_id)):
            cmd = ["aws", "ec2", "describe-security-group-rules", "--filters"]
            cmd += [f"Name=group-id,Values={','.join(chunk)}"]
            cmd += (["--region", region] if region else []) + ["--output", "json"]
            for rule in _json_or_warn(runner, cmd, warnings).get("SecurityGroupRules", []):
                parent = by_id.get(rule.get("GroupId", ""))
                if parent is None:
                    continue
                direction = "egress" if rule.get("IsEgress") else "ingress"
                children.append(
                    make_record(
                        "aws",
                        "ec2:security-group-rule",
                        rule["SecurityGroupRuleId"],
                        f"{parent['name']}-{direction}-{_rule_label(rule)}",
                        region,
                        {t["Key"]: t["Value"] for t in rule.get("Tags", [])},
                        {
                            "direction": direction,
                            "parent": parent["id"],
                            "match": {"security_group_id": parent["id"]},
                        },
                    )
                )
    for rec in records:
        arn = rec["attributes"].get("arn", "")
        if rec["native_type"] != "iam:role" or ":role/aws-service-role/" in arn:
            continue
        role = rec["attributes"]["leaf"]
        base = ["aws", "iam"]
        tail = ["--role-name", role, "--output", "json"]
        attached = _json_or_warn(runner, [*base, "list-attached-role-policies", *tail], warnings)
        for pol in attached.get("AttachedPolicies", []):
            children.append(
                make_record(
                    "aws",
                    "iam:role-policy-attachment",
                    f"{role}/{pol['PolicyArn']}",
                    f"{rec['name']}-{pol['PolicyName']}",
                    attributes={"parent": rec["id"]},
                )
            )
        inline = _json_or_warn(runner, [*base, "list-role-policies", *tail], warnings)
        for name in inline.get("PolicyNames", []):
            children.append(
                make_record(
                    "aws",
                    "iam:role-policy",
                    f"{role}:{name}",
                    f"{rec['name']}-{name}",
                    attributes={"parent": rec["id"]},
                )
            )
    return children


# --------------------------------------------------------------------------- GCP


def parse_gcp(data: list[dict[str, Any]]) -> list[Record]:
    """Parse `gcloud asset search-all-resources --format=json` output."""
    records = []
    for item in data:
        full = item["name"]  # //compute.googleapis.com/projects/p/zones/z/instances/vm
        rid = full.split("/", 3)[3] if full.startswith("//") else full
        if item["assetType"] == "container.googleapis.com/Cluster":
            rid = rid.replace("/zones/", "/locations/")  # provider only accepts locations/
        leaf = rid.rsplit("/", 1)[-1]
        project = ""
        if rid.startswith("projects/"):
            project = rid.split("/")[1]
        attrs = {"full_name": full, "project": project, "leaf": leaf}
        email = (item.get("additionalAttributes") or {}).get("email") or ""
        if not email and "@" in leaf:
            email = leaf
        if email:
            attrs["email"] = email
        records.append(
            make_record(
                "gcp",
                item["assetType"],
                rid,
                item.get("displayName") or leaf,
                item.get("location", ""),
                item.get("labels") or {},
                attrs,
            )
        )
    return records


def gcp_command(scope: str, asset_types: Sequence[str], query: str | None) -> list[str]:
    cmd = ["gcloud", "asset", "search-all-resources", f"--scope={scope}", "--format=json"]
    if asset_types:
        cmd.append(f"--asset-types={','.join(asset_types)}")
    if query:
        cmd.append(f"--query={query}")
    return cmd


# ------------------------------------------------------------------------- Azure


def normalize_azure_id(rid: str) -> str:
    """azurerm import IDs are case-sensitive on segment names; Resource Graph may lowercase them."""
    parts = rid.split("/")
    fixed = {"subscriptions": "subscriptions", "resourcegroups": "resourceGroups"}
    for i, part in enumerate(parts):
        if i % 2 == 1 and part.lower() in fixed:
            parts[i] = fixed[part.lower()]
    return "/".join(parts)


def parse_azure(data: Any) -> list[Record]:
    """Parse `az graph query` ({"data": [...]}) or `az resource list` ([...]) output."""
    rows = data.get("data", []) if isinstance(data, dict) else data
    records = []
    for row in rows:
        attrs = {
            "subscription_id": row.get("subscriptionId", ""),
            "resource_group": row.get("resourceGroup", ""),
            "leaf": row["name"],
        }
        if row.get("osType"):
            attrs["os_type"] = row["osType"]
        if row.get("kind"):
            attrs["kind"] = row["kind"]
        records.append(
            make_record(
                "azure",
                row["type"].lower(),
                normalize_azure_id(row["id"]),
                row["name"],
                row.get("location", ""),
                row.get("tags") or {},
                attrs,
            )
        )
    return records


AZURE_RG_RE = re.compile(r"^[-\w.()]{1,90}$")


def azure_kql(resource_group: str | None) -> str:
    query = (
        "Resources"
        " | union (ResourceContainers"
        " | where type =~ 'microsoft.resources/subscriptions/resourcegroups')"
    )
    if resource_group:
        if not AZURE_RG_RE.match(resource_group):
            raise SystemExit(f"invalid Azure resource group name: {resource_group!r}")
        query += f" | where resourceGroup =~ '{resource_group}'"
    return query + (
        " | extend osType = tostring(properties.storageProfile.osDisk.osType)"
        " | project id, name, type, location, resourceGroup, subscriptionId, tags, kind, osType"
    )


def azure_command(subscription: str | None, resource_group: str | None, source: str) -> list[str]:
    if source == "resource-list":
        cmd = ["az", "resource", "list", "-o", "json"]
        if resource_group:
            cmd += ["--resource-group", resource_group]
        if subscription:
            cmd += ["--subscription", subscription]
        return cmd
    cmd = ["az", "graph", "query", "-q", azure_kql(resource_group), "--first", "1000", "-o", "json"]
    if subscription:
        cmd += ["--subscriptions", subscription]
    return cmd


def azure_graph_fetch(cmd: Sequence[str], runner: Runner) -> dict[str, Any]:
    """Run `az graph query`, following skip_token pages (1000 rows per call)."""
    rows: list[dict[str, Any]] = []
    page = json.loads(runner(cmd) or "{}")
    rows += page.get("data", [])
    while token := page.get("skip_token"):
        page = json.loads(runner([*cmd, "--skip-token", token]) or "{}")
        rows += page.get("data", [])
    return {"data": rows}


# ----------------------------------------------------------------------- Generic


def parse_generic(text: str) -> list[Record]:
    """Parse a user list of {tf_type, import_id, name} as JSON array or CSV with header."""
    stripped = text.lstrip()
    rows = json.loads(text) if stripped.startswith("[") else list(csv.DictReader(text.splitlines()))
    records = []
    for row in rows:
        tf_type, import_id = row["tf_type"].strip(), row["import_id"].strip()
        name = (row.get("name") or import_id.rsplit("/", 1)[-1]).strip()
        records.append(make_record("generic", tf_type, import_id, name, attributes={"leaf": name}))
    return records


# --------------------------------------------------------------------------- CLI


def discover(args: argparse.Namespace, runner: Runner = run_cli) -> list[Record]:
    text = Path(args.input).read_text() if args.input else None
    if args.cloud == "generic":
        if text is None:
            raise SystemExit("generic discovery needs --input (JSON or CSV)")
        return parse_generic(text)
    if text is None:
        if args.cloud == "aws":
            cmd = aws_command(args.region, args.tag, args.source or "tagging", args.query)
        elif args.cloud == "gcp":
            if not args.scope:
                raise SystemExit(
                    "gcp discovery needs --scope (projects/ID, folders/N or organizations/N)"
                )
            cmd = gcp_command(args.scope, args.asset_type, args.query)
        else:
            source = args.source or "graph"
            cmd = azure_command(args.subscription, args.resource_group, source)
            if source == "graph":
                return parse_azure(azure_graph_fetch(cmd, runner))
        text = runner(cmd)
    data = json.loads(text or "null") or []
    parser = {"aws": parse_aws, "gcp": parse_gcp, "azure": parse_azure}[args.cloud]
    if args.cloud == "aws" and isinstance(data, list):
        data = {}
    records = parser(data)
    warnings: list[str] = []
    if args.cloud == "aws" and not args.input and not args.no_iam:
        seen = {r["id"] for r in records if r["native_type"] == "iam:role"}
        records += [r for r in aws_iam_roles(args.tag, runner, warnings) if r["id"] not in seen]
        seen = {r["id"] for r in records if r["native_type"] == "iam:policy"}
        records += [r for r in aws_iam_policies(args.tag, runner, warnings) if r["id"] not in seen]
    vpc_children: list[Record] = []
    if args.cloud == "aws" and not args.input:
        failed: list[str] = []
        match_failed: list[str] = []
        records, vpc_children, ghosts = aws_vpc_details(records, runner, failed, match_failed)
        for failure in match_failed:
            print(
                f"note: {failure}: only matters when matching existing config, which will not "
                "find these resources by VPC",
                file=sys.stderr,
            )
        for failure in failed:
            print(
                f"INCOMPLETE: {failure}: VPC defaults may have the wrong type, and route table or "
                "DHCP options associations may be missing. Run discovery again before mapping",
                file=sys.stderr,
            )
        vpcs = {r["id"] for r in records if r["native_type"] == "ec2:vpc"}
        for vpc in sorted({r["attributes"].get("in_vpc", "") for r in records} - vpcs - {""}):
            print(
                f"note: {vpc} holds some of these resources but is not in the inventory itself "
                "(tags do not match, or never tagged)",
                file=sys.stderr,
            )
        for rec in ghosts:
            print(
                f"note: dropped {rec['native_type']} {rec['id']} ({rec['name']}): listed, but EC2 "
                "has no such resource (deleted, or never created)",
                file=sys.stderr,
            )
    if args.cloud == "aws" and not args.input and not args.no_children:
        children = aws_children(records, runner, warnings) + vpc_children
        # Resource Explorer also lists rules by ARN, without a direction: keep the child copy
        # (by type too: a DHCP options association has its VPC's ID)
        listed = {(c["native_type"], c["id"]) for c in children}
        records = [r for r in records if (r["native_type"], r["id"]) not in listed] + children
    for warning in warnings:
        print(f"warning: {warning} (skipped; see --no-iam / --no-children)", file=sys.stderr)
    return records


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tfimport.discover", description=__doc__.split("\n")[0])
    p.add_argument("cloud", choices=["aws", "gcp", "azure", "generic"])
    p.add_argument("--input", help="parse this saved CLI output / list instead of calling the CLI")
    p.add_argument("--region", help="AWS region")
    p.add_argument(
        "--no-children",
        action="store_true",
        help="aws: skip listing security group rules, IAM role policies, and route table "
        "and DHCP options associations",
    )
    p.add_argument(
        "--no-iam",
        action="store_true",
        help="aws: skip IAM roles and customer-managed policies (listed with the IAM API, "
        "filtered by --tag)",
    )
    p.add_argument("--tag", action="append", default=[], help="AWS tag filter key=value")
    p.add_argument("--source", help="aws: tagging|resource-explorer; azure: graph|resource-list")
    p.add_argument("--query", help="AWS Resource Explorer or GCP asset query string")
    p.add_argument("--scope", help="GCP scope: projects/ID, folders/N or organizations/N")
    p.add_argument("--asset-type", action="append", default=[], help="GCP asset type filter")
    p.add_argument("--subscription", help="Azure subscription ID")
    p.add_argument("--resource-group", help="Azure resource group")
    p.add_argument("-o", "--output", help="write JSON here (default: stdout)")
    return p


def main(argv: Sequence[str] | None = None, runner: Runner = run_cli) -> int:
    args = build_parser().parse_args(argv)
    try:
        records = discover(args, runner)
    except (RuntimeError, FileNotFoundError) as exc:
        raise SystemExit(f"discovery failed: {exc}") from exc
    out = json.dumps(records, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(out)
        print(f"wrote {len(records)} resources to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
