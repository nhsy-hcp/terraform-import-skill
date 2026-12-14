#!/usr/bin/env python3
"""Compare a fixture's Terraform state with the state the skill's import produced.

Usage: e2e_compare.py FIXTURE.json IMPORTED.json   (both from `terraform show -json`)

Every managed resource of the fixture must be in the imported state with the same type
and ID, and nothing else may be. Standalone `aws_route` and `aws_network_acl_rule`
resources count as imported when their route table or network ACL lists them inline.
Prints what is missing or extra and exits 1 if there is any.

Usage: e2e_compare.py --addresses FIXTURE.json IMPORTED.json
Both states must hold the same resources at the same addresses.

Usage: e2e_compare.py --plan FIXTURE.json PLAN.json
The plan must import every resource of the fixture, create and delete nothing, and change
only settings that live in Terraform's state and not in AWS (STATE_ONLY).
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

# Arguments with no counterpart in AWS: an import cannot read them, so they show as changes.
STATE_ONLY = {"force_destroy", "force_detach_policies", "revoke_rules_on_delete", "skip_destroy"}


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


def by_address(state: dict[str, Any]) -> dict[str, Key]:
    return {r["address"]: resource_key(r) for r in managed(state["values"]["root_module"])}


def compare_addresses(fixture: dict[str, Any], imported: dict[str, Any]) -> list[str]:
    want, have = by_address(fixture), by_address(imported)
    return [
        f"{address}: fixture {want.get(address)}, imported {have.get(address)}"
        for address in sorted(set(want) | set(have))
        if want.get(address) != have.get(address)
    ]


def check_plan(fixture: dict[str, Any], plan: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(problems, state-only changes) of a plan that should only import the fixture."""
    problems, state_only = [], []
    imported = set()
    for rc in plan.get("resource_changes", []):
        if rc["mode"] != "managed":
            continue
        change = rc["change"]
        if change.get("importing"):
            imported.add(rc["address"])
        if change["actions"] == ["no-op"]:
            continue
        if change["actions"] != ["update"]:
            problems.append(f"{rc['address']}: {'/'.join(change['actions'])}")
            continue
        before, after, unknown = change["before"], change["after"], change["after_unknown"]
        for attr in sorted({*before, *after, *unknown}):
            if before.get(attr) == after.get(attr) and not unknown.get(attr):
                continue
            text = f"{rc['address']}.{attr}: {before.get(attr)!r} -> {after.get(attr)!r}"
            (state_only if attr in STATE_ONLY else problems).append(text)
    problems += [f"{a}: not imported" for a in sorted(set(by_address(fixture)) - imported)]
    return problems, state_only


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] in ("--addresses", "--plan"):
        fixture, other = (json.loads(Path(p).read_text()) for p in argv[1:])
        if argv[0] == "--addresses":
            problems, good = compare_addresses(fixture, other), "same resources, same addresses"
        else:
            problems, state_only = check_plan(fixture, other)
            good = f"the plan imports everything; state-only changes: {state_only or 'none'}"
        print("\n".join(problems) or good)
        return 1 if problems else 0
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
