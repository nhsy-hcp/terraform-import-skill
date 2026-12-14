#!/usr/bin/env python3
"""Compare a fixture's Terraform state with the state the skill's import produced.

Usage: e2e_compare.py FIXTURE.json IMPORTED.json   (both from `terraform show -json`)

Every managed resource of the fixture must be in the imported state with the same type
and ID, and nothing else may be. Standalone `aws_route` and `aws_network_acl_rule`
resources count as imported when their route table or network ACL lists them inline.
Prints what is missing or extra and exits 1 if there is any.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

Key = tuple[str, str]
ROUTE_TABLES = ("aws_route_table", "aws_default_route_table")
NETWORK_ACLS = ("aws_network_acl", "aws_default_network_acl")
# attribute of aws_route -> attribute of an inline route entry
DESTINATIONS = {
    "destination_cidr_block": "cidr_block",
    "destination_ipv6_cidr_block": "ipv6_cidr_block",
    "destination_prefix_list_id": "destination_prefix_list_id",
}


def managed(module: dict[str, Any]) -> Iterable[dict[str, Any]]:
    yield from (r for r in module.get("resources", []) if r.get("mode") == "managed")
    for child in module.get("child_modules", []):
        yield from managed(child)


def resource_key(res: dict[str, Any]) -> Key:
    rtype, v = res["type"], res["values"]
    if rtype == "aws_iam_role_policy_attachment":
        return rtype, f"{v['role']}/{v['policy_arn']}"
    if rtype == "aws_route":
        dest = next(v[a] for a in DESTINATIONS if v.get(a))
        return rtype, f"{v['route_table_id']} {dest}"
    if rtype == "aws_network_acl_rule":
        direction = "egress" if v.get("egress") else "ingress"
        return rtype, f"{v['network_acl_id']} {direction} {v['rule_number']}"
    return rtype, v["id"]


def inline_keys(res: dict[str, Any]) -> set[Key]:
    """Keys of the routes or ACL rules a resource manages inline."""
    rtype, v = res["type"], res["values"]
    keys: set[Key] = set()
    if rtype in ROUTE_TABLES:
        for route in v.get("route") or []:
            for attr in DESTINATIONS.values():
                if route.get(attr):
                    keys.add(("aws_route", f"{v['id']} {route[attr]}"))
    if rtype in NETWORK_ACLS:
        for direction in ("ingress", "egress"):
            for rule in v.get(direction) or []:
                keys.add(("aws_network_acl_rule", f"{v['id']} {direction} {rule['rule_no']}"))
    return keys


def compare(fixture: dict[str, Any], imported: dict[str, Any]) -> tuple[list[Key], list[Key]]:
    """(missing, extra) resource keys."""
    want = {resource_key(r) for r in managed(fixture["values"]["root_module"])}
    resources = list(managed(imported["values"]["root_module"]))
    have = {resource_key(r) for r in resources}
    inline = set().union(*(inline_keys(r) for r in resources))
    return sorted(want - have - inline), sorted(have - want)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    missing, extra = compare(*(json.loads(Path(p).read_text()) for p in argv))
    for label, keys in (("missing", missing), ("extra", extra)):
        for rtype, rid in keys:
            print(f"{label}: {rtype} {rid}")
    if not missing and not extra:
        print("imported state matches the fixture")
    return 1 if missing or extra else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
