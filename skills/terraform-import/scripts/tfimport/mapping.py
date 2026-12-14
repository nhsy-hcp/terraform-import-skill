"""Map normalized inventory records to Terraform resource types and import IDs.

Usage:
    python3 -m tfimport.mapping .tmp/inventory.json -o .tmp/mapped.json
    python3 -m tfimport.mapping .tmp/inventory.json --extra my-mappings.json --exclude 'iam:*'

Output: {"mapped": [record + tf_type + import_id], "unmapped": [record + reason]}.
A mapping entry may list `companions`: settings resources that hold part of the parent's
configuration (an S3 bucket's versioning, encryption, ...). Each becomes its own mapped
record with `companion_of` set; skip them all with --no-companions or some with --exclude.
A table is printed to stderr for review.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

MAPPINGS_DIR = Path(__file__).parent / "mappings"
Record = dict[str, Any]


def load_mappings(cloud: str, extra: Sequence[Path] = ()) -> dict[str, dict[str, Any]]:
    table: dict[str, dict[str, Any]] = {}
    builtin = MAPPINGS_DIR / f"{cloud}.json"
    if builtin.exists():
        table.update(json.loads(builtin.read_text()))
    for path in extra:
        table.update(json.loads(Path(path).read_text()))
    table.pop("_doc", None)
    return table


def template_fields(record: Record) -> dict[str, Any]:
    fields = {k: v for k, v in record["attributes"].items() if isinstance(v, str)}
    fields.update(id=record["id"], name=record["name"], region=record["region"])
    return fields


def map_record(record: Record, table: dict[str, dict[str, Any]]) -> Record:
    """Return the record with tf_type/import_id, or with an `unmapped_reason`."""
    out = dict(record)
    if record["cloud"] == "generic":
        out.update(tf_type=record["native_type"], import_id=record["id"])
        return out
    entry = table.get(record["native_type"])
    if entry is None:
        out["unmapped_reason"] = f"no mapping for {record['native_type']}"
        return out
    fields = template_fields(record)
    tf_type = entry.get("tf_type")
    if tf_type is None and (by := entry.get("tf_type_by")):
        tf_type = by["values"].get(fields.get(by["attribute"], ""))
        if tf_type is None:
            value = fields.get(by["attribute"])
            out["unmapped_reason"] = f"no tf_type for {by['attribute']}={value!r}"
            if entry.get("hint"):
                out["unmapped_reason"] += f" ({entry['hint']})"
            return out
    try:
        import_id = entry["import_id"].format_map(fields)
    except KeyError as exc:
        out["unmapped_reason"] = f"import_id template needs missing field {exc}"
        return out
    out.update(tf_type=tf_type, import_id=import_id)
    if entry.get("note"):
        out["note"] = entry["note"]
    companions = []
    for comp in entry.get("companions", []):
        companions.append(
            {
                **record,
                "tf_type": comp["tf_type"],
                "import_id": comp["import_id"].format_map(fields),
                "companion_of": f"{tf_type} {import_id}",
                **({"note": comp["note"]} if comp.get("note") else {}),
            }
        )
    if companions:
        out["companions"] = companions
    return out


def map_inventory(
    records: Sequence[Record],
    extra: Sequence[Path] = (),
    exclude: Sequence[str] = (),
    companions: bool = True,
) -> dict[str, list[Record]]:
    tables: dict[str, dict[str, dict[str, Any]]] = {}
    mapped, unmapped = [], []
    # children (security group rules, role policies) follow their parent out
    excluded_ids = {r["id"] for r in records if _type_excluded(r["native_type"], exclude)}
    for rec in records:
        if _type_excluded(rec["native_type"], exclude):
            continue
        if rec["attributes"].get("parent") in excluded_ids:
            continue
        if rec["cloud"] not in tables:
            tables[rec["cloud"]] = load_mappings(rec["cloud"], extra)
        result = map_record(rec, tables[rec["cloud"]])
        extra_records = result.pop("companions", [])
        (unmapped if "unmapped_reason" in result else mapped).append(result)
        if companions:
            mapped += [c for c in extra_records if not _excluded(c["tf_type"], exclude)]
    return {"mapped": mapped, "unmapped": unmapped}


def _excluded(value: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatch(value, pat) for pat in patterns)


def _type_excluded(native_type: str, patterns: Sequence[str]) -> bool:
    """Excluding `ec2:route-table` also excludes the VPC default, `ec2:route-table/main`."""
    base = native_type.removesuffix("/default").removesuffix("/main")
    return _excluded(native_type, patterns) or _excluded(base, patterns)


def render_table(result: dict[str, list[Record]]) -> str:
    rows = [("TF TYPE", "NAME", "IMPORT ID")]
    rows += [(r["tf_type"], r["name"], r["import_id"]) for r in result["mapped"]]
    width = [max(len(row[i]) for row in rows) for i in range(2)]
    lines = [f"{a:<{width[0]}}  {b:<{width[1]}}  {c}" for a, b, c in rows]
    if result["unmapped"]:
        lines += ["", "UNMAPPED:"]
        for r in result["unmapped"]:
            lines.append(f"  {r['native_type']}  {r['id']}  ({r['unmapped_reason']})")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tfimport.mapping", description=__doc__.split("\n")[0])
    p.add_argument("inventory", type=Path, help="output of tfimport.discover")
    p.add_argument("--extra", action="append", default=[], type=Path, help="extra mapping JSON")
    p.add_argument(
        "--exclude", action="append", default=[], help="native_type or companion tf_type glob"
    )
    p.add_argument("--no-companions", action="store_true", help="skip companion resources")
    p.add_argument("-o", "--output", type=Path, help="write JSON here (default: stdout)")
    args = p.parse_args(argv)
    result = map_inventory(
        json.loads(args.inventory.read_text()), args.extra, args.exclude, not args.no_companions
    )
    out = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(out)
    else:
        sys.stdout.write(out)
    print(render_table(result), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
