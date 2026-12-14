"""Clean `terraform plan -generate-config-out` output.

- with --diagnostics (`terraform validate -json` output for the same file): drops
  attributes the provider rejects (computed-only, unknown keys, "Argument is computed")
  and the empty side of conflicting arguments; reports deprecated blocks
- removes the generator header comments and `attr = null` lines
- applies per-type drop rules from cleanup_rules.json
- drops `region = "<r>"` from aws_* resources when it equals the default AWS provider's
  region (read from the other .tf files in the directory, or --provider-region)
- removes inline blocks whose settings an imported companion resource now owns
  (`aws_s3_bucket.versioning` when `aws_s3_bucket_versioning` is imported)
- replaces hard-coded IDs of other imported resources with references
- reports `# sensitive` attributes that must become variables

Usage:
    terraform -chdir=DIR validate -json > .tmp/validate.json
    python3 -m tfimport.cleanup DIR/generated.tf --imports DIR/imports.tf \
        --diagnostics .tmp/validate.json [-o cleaned.tf]

Prints a JSON summary. Rewrites the file in place unless -o is given.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from tfimport.gen_imports import parse_import_blocks

RULES_FILE = Path(__file__).parent / "cleanup_rules.json"
RESOURCE_RE = re.compile(r'^resource\s+"([\w-]+)"\s+"([\w-]+)"\s*\{\s*$')
ATTR_RE = re.compile(r"^\s*([\w-]+)\s*=\s*(.*?)\s*$")
NULL_RE = re.compile(r"^\s*[\w-]+\s*=\s*null\s*$")
BLOCK_RE = re.compile(r'^[\w-]+(\s+"[^"]*")*\s*\{$')
HEREDOC_RE = re.compile(r"<<-?([A-Za-z_][A-Za-z0-9_]*)\s*$")
STRING_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')
COMMENT_RE = re.compile(r"(#|//).*$")
# IDs specific enough to replace automatically. Name-style IDs ("app-role", a bucket
# name) can match unrelated strings, so they are only reported as candidates.
AWS_ID_RE = re.compile(r"^[a-z]+(?:-[a-z]+)*-[0-9a-f]{8,17}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
GENERATED_HEADER = ("# __generated__", "# Please review these resources")
# validate diagnostics whose attribute must be removed from the config
DROP_SUMMARIES = {
    "Value for unconfigurable attribute",
    "Invalid or unknown key",
    "Argument is computed",
}
CONFLICT_SUMMARY = "Conflicting configuration arguments"
CONFLICT_RE = re.compile(r'^"([\w.-]+)": conflicts with ([\w.-]+)')
UNCONFIGURABLE_RE = re.compile(r'Can\'t configure a value for "([\w.-]+)"')
DEPRECATED_SUMMARY = "Argument is deprecated"
EMPTY_VALUES = {'""', "null", "[]", "{}", "false", "0"}
GCP_SELF_LINK_PREFIX = "https://www.googleapis.com/compute/v1/"
# Values under these keys are free text, never references.
NO_REF_KEYS = {"name", "description", "display_name", "tags", "tags_all", "labels", "comment"}


PROVIDER_AWS_RE = re.compile(r'^provider\s+"aws"\s*\{\s*$')


def _top_level_attrs(body: Sequence[str]) -> list[tuple[str, str]]:
    """`key = value` pairs at the first level of a block body (nested blocks skipped)."""
    out, depth, heredoc = [], 0, None
    for line in body:
        if heredoc:
            heredoc = None if line.strip() == heredoc else heredoc
            continue
        if depth == 0 and (m := ATTR_RE.match(line)):
            out.append((m.group(1), m.group(2)))
        code = _code_only(line)
        depth += sum(code.count(c) for c in "{[(") - sum(code.count(c) for c in "}])")
        heredoc = _heredoc_marker(line)
    return out


def provider_region(directory: Path, skip: str = "") -> str | None:
    """The literal `region` of the default (unaliased) `provider "aws"` block, if any."""
    found: list[str | None] = []
    for path in sorted(directory.glob("*.tf")):
        if path.name == skip:
            continue
        lines = path.read_text().splitlines()
        for i, line in enumerate(lines):
            if not PROVIDER_AWS_RE.match(line):
                continue
            attrs = dict(_top_level_attrs(lines[i + 1 : _attr_span(lines, i) - 1]))
            if "alias" in attrs:
                continue
            value = attrs.get("region", "")
            found.append(value[1:-1] if STRING_RE.fullmatch(value) else None)
    return found[0] if len(found) == 1 else None


def load_rules() -> dict[str, Any]:
    rules = json.loads(RULES_FILE.read_text())
    rules.pop("_doc", None)
    return rules


def id_shaped(value: str) -> bool:
    return (
        "/" in value
        or value.startswith("arn:")
        or bool(AWS_ID_RE.match(value))
        or bool(UUID_RE.match(value))
    )


def reference_map(
    imports: Sequence[tuple[str, str, str]], ref_attrs: dict[str, str] | None = None
) -> dict[str, tuple[str, str]]:
    """import_id (and GCP self_link) -> (address, attribute expression).

    The attribute is the one whose value equals the import ID: `arn` for ARN IDs,
    `ref_attrs[type]` where the import ID is not the resource's `id`, else `id`.
    """
    ref_attrs = ref_attrs or {}
    refs: dict[str, tuple[str, str]] = {}
    for tf_type, tf_name, import_id in imports:
        address = f"{tf_type}.{tf_name}"
        attr = "arn" if import_id.startswith("arn:") else ref_attrs.get(tf_type, "id")
        # A bucket and its companions share an import ID: the first (parent) one wins.
        refs.setdefault(import_id, (address, f"{address}.{attr}"))
        if tf_type.startswith("google_compute_"):
            refs.setdefault(GCP_SELF_LINK_PREFIX + import_id, (address, f"{address}.self_link"))
    return refs


def _code_only(line: str) -> str:
    """The line with string contents and trailing comments removed (for brace counting)."""
    return COMMENT_RE.sub("", STRING_RE.sub('""', line))


def _heredoc_marker(line: str) -> str | None:
    m = HEREDOC_RE.search(_code_only(line))
    return m.group(1) if m else None


def _attr_span(lines: Sequence[str], start: int) -> int:
    """Index one past the last line of the attribute starting at lines[start].

    Follows (), [] and {} across lines and skips heredoc bodies, so values such as
    `policy = jsonencode(` + newline + `{...})` are removed whole.
    """
    end, balance = start, 0
    while end < len(lines):
        line = lines[end]
        code = _code_only(line)
        balance += sum(code.count(c) for c in "{[(") - sum(code.count(c) for c in "}])")
        end += 1
        if marker := _heredoc_marker(line):
            while end < len(lines) and lines[end].strip() != marker:
                end += 1
            end = min(end + 1, len(lines))
        if balance <= 0:
            break
    return end


def _address_at(lines: Sequence[str], index: int) -> str:
    for i in range(index, -1, -1):
        if m := RESOURCE_RE.match(lines[i]):
            return f"{m.group(1)}.{m.group(2)}"
    return "?"


def _enclosing_block(lines: Sequence[str], index: int) -> int:
    """Index of the line that opens the innermost block or value containing lines[index]."""
    depth = 0
    for i in range(index - 1, -1, -1):
        code = _code_only(lines[i])
        depth += sum(code.count(c) for c in "}])") - sum(code.count(c) for c in "{[(")
        if depth < 0:
            return i
    return -1


def _resource_bodies(lines: Sequence[str]) -> list[tuple[str, str, int, int]]:
    """(type, name, first body line, closing line) of each top-level resource block."""
    out, i = [], 0
    while i < len(lines):
        if m := RESOURCE_RE.match(lines[i]):
            end = _attr_span(lines, i)
            out.append((m.group(1), m.group(2), i + 1, end - 1))
            i = end
        else:
            i += 1
    return out


def drop_replaced(
    text: str,
    imports: Sequence[tuple[str, str, str]],
    replaced_by: dict[str, dict[str, str]],
    ref_from: dict[str, dict[str, str]],
) -> tuple[str, list[str]]:
    """Remove a parent's inline blocks/attributes that an imported child resource manages.

    Per parent: `aws_security_group.a.ingress` goes only when an imported ingress rule
    names group a (its `security_group_id`, per `_ref_from`), not because some other
    group's rules are imported.
    """
    lines = text.splitlines()
    import_ids = {(t, n): i for t, n, i in imports}
    resources = _resource_bodies(lines)
    # child type -> parent import IDs its imported resources point at
    covered: dict[str, set[str]] = {}
    for rtype, name, start, end in resources:
        if (rtype, name) not in import_ids:
            continue
        for key, value in _top_level_attrs(lines[start:end]):
            if key in ref_from.get(rtype, {}) and STRING_RE.fullmatch(value):
                covered.setdefault(rtype, set()).add(value[1:-1])
    drop: set[int] = set()
    dropped: list[str] = []
    for rtype, name, start, end in resources:
        parent_id = import_ids.get((rtype, name))
        if rtype not in replaced_by or parent_id is None:
            continue
        depth, heredoc, i = 0, None, start
        while i < end:
            line = lines[i]
            if heredoc:
                heredoc = None if line.strip() == heredoc else heredoc
                i += 1
                continue
            key = line.split("=")[0].split("{")[0].strip()
            owner = replaced_by[rtype].get(key) if depth == 0 else None
            if owner and parent_id in covered.get(owner, set()):
                span = _attr_span(lines, i)
                drop.update(range(i, span))
                dropped.append(f"{rtype}.{name}.{key} (managed by {owner})")
                i = span
                continue
            code = _code_only(line)
            depth += sum(code.count(c) for c in "{[(") - sum(code.count(c) for c in "}])")
            heredoc = _heredoc_marker(line)
            i += 1
    kept = [line for i, line in enumerate(lines) if i not in drop]
    return "\n".join(kept) + "\n", sorted(set(dropped))


def _first_word(deprecated: str) -> str:
    """`aws_s3_bucket.b: versioning is deprecated...` -> `versioning`."""
    return deprecated.split(": ", 1)[-1].split(" ", 1)[0]


def _leaf(path: str) -> str:
    """`blk.0.a` -> `a` (validate reports nested attributes as dotted paths)."""
    return path.rsplit(".", 1)[-1]


def _is_current(diag: dict[str, Any], lines: Sequence[str], index: int, name: str) -> bool:
    """True when the diagnostic still describes lines[index].

    `validate -json` includes a snippet of the code it checked; if the file changed
    since (a second cleanup run with the same diagnostics), the line no longer
    matches and acting on it would delete the wrong attribute.
    """
    snippet = diag.get("snippet") or {}
    code, first = snippet.get("code"), snippet.get("start_line")
    if isinstance(code, str) and isinstance(first, int):
        offset = index + 1 - first
        expected = code.splitlines()
        return 0 <= offset < len(expected) and expected[offset].rstrip() == lines[index].rstrip()
    detail = diag.get("detail") or ""
    named = UNCONFIGURABLE_RE.search(detail) or CONFLICT_RE.match(detail.strip())
    return bool(named) and _leaf(named.group(1)) == name


def redundant_attrs(
    text: str, redundant_if: dict[str, dict[str, dict[str, str]]]
) -> dict[int, str]:
    """Line index -> `address.attribute` of attributes another one makes redundant."""
    lines = text.splitlines()
    found: dict[int, str] = {}
    for rtype, name, start, end in _resource_bodies(lines):
        rules = redundant_if.get(rtype)
        if not rules:
            continue
        attrs = dict(_top_level_attrs(lines[start:end]))
        for key, others in rules.items():
            if key not in attrs or attrs[key] in EMPTY_VALUES:
                continue
            if any(
                attrs.get(other, "null") not in EMPTY_VALUES
                if want == "*"
                else attrs.get(other) == want
                for other, want in others.items()
            ):
                at = next(
                    i
                    for i in range(start, end)
                    if (m := ATTR_RE.match(lines[i])) and m.group(1) == key
                )
                found[at] = f"{rtype}.{name}.{key}"
    return found


def apply_diagnostics(
    text: str,
    diagnostics: Sequence[dict[str, Any]],
    filename: str,
    redundant: dict[int, str] | None = None,
) -> tuple[str, dict[str, list[str]]]:
    """Act on `terraform validate -json` diagnostics that point at lines of `text`.

    Lines in `redundant` are dropped; diagnostics about them are already settled.
    """
    lines = text.splitlines()
    report = empty_report()
    redundant = redundant or {}
    drop: set[int] = set()
    for index in redundant:
        drop.update(range(index, _attr_span(lines, index)))
    removed: set[tuple[int, str]] = set()  # (enclosing block line, attribute) dropped as empty
    conflicts: list[tuple[str, int, str, str, str]] = []
    for diag in diagnostics:
        summary, detail = diag.get("summary", ""), (diag.get("detail") or "").strip()
        rng = diag.get("range") or {}
        line_no = (rng.get("start") or {}).get("line")
        if Path(rng.get("filename") or "").name != filename or not line_no:
            report["unhandled"].append(f"{summary}: {detail.splitlines()[0] if detail else ''}")
            continue
        index = line_no - 1
        if index >= len(lines):
            report["stale"].append(f"{summary} (line {line_no} is past the end of the file)")
            continue
        address = _address_at(lines, index)
        attr = ATTR_RE.match(lines[index])
        if index in redundant and attr and _is_current(diag, lines, index, attr.group(1)):
            continue
        if summary == DEPRECATED_SUMMARY:
            report["deprecated"].append(f"{address}: {' '.join(detail.split())}")
            continue
        if (
            summary not in DROP_SUMMARIES
            and summary != CONFLICT_SUMMARY
            and diag.get("severity") == "error"
            and attr
            and attr.group(2) in EMPTY_VALUES
            and _is_current(diag, lines, index, attr.group(1))
        ):
            # e.g. `ipv6_cidr_block = ""` is not a valid CIDR block: the generator wrote out
            # an unset value that the provider does not accept back
            drop.update(range(index, _attr_span(lines, index)))
            report["removed_by_diagnostics"].append(
                f"{address}.{attr.group(1)} (empty value rejected: {summary.strip(' :')})"
            )
            continue
        if summary not in DROP_SUMMARIES and summary != CONFLICT_SUMMARY:
            report["unhandled"].append(f"{address} line {line_no}: {summary}")
            continue
        if not attr or not _is_current(diag, lines, index, attr.group(1)):
            report["stale"].append(f"{address} line {line_no}: {summary}")
            continue
        name, block = attr.group(1), _enclosing_block(lines, index)
        if summary in DROP_SUMMARIES:
            drop.update(range(index, _attr_span(lines, index)))
            report["removed_by_diagnostics"].append(f"{address}.{name} ({summary})")
        elif attr.group(2) in EMPTY_VALUES:
            drop.update(range(index, _attr_span(lines, index)))
            removed.add((block, name))
            report["removed_by_diagnostics"].append(f"{address}.{name} (empty side of conflict)")
        else:
            m = CONFLICT_RE.match(detail)
            partner = _leaf(m.group(2)) if m else ""
            conflicts.append((address, block, name, partner, detail))
    for address, block, name, partner, detail in conflicts:
        # Resolved when the other side, in the same block, was empty and got dropped, or is
        # redundant.
        if (block, partner) not in removed and f"{address}.{partner}" not in redundant.values():
            text_ = f"{name} conflicts with {partner}" if partner else detail
            report["conflicts"].append(f"{address}: {text_}")
    kept = [line for i, line in enumerate(lines) if i not in drop]
    for key in report:
        report[key] = sorted(set(report[key]))
    return "\n".join(kept) + "\n", report


def empty_report() -> dict[str, list[str]]:
    return {
        "removed_by_diagnostics": [],
        "conflicts": [],
        "deprecated": [],
        "stale": [],
        "unhandled": [],
    }


def load_diagnostics(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise SystemExit(
            f"{path} is not `terraform validate -json` output (did init fail?): {exc}"
        ) from exc
    return data.get("diagnostics") or []


def clean(
    text: str,
    imports: Sequence[tuple[str, str, str]],
    rules: dict[str, Any] | None = None,
    diagnostics: Sequence[dict[str, Any]] = (),
    filename: str = "generated.tf",
    region: str | None = None,
) -> tuple[str, dict[str, Any]]:
    rules = load_rules() if rules is None else dict(rules)
    ref_from: dict[str, dict[str, str]] = rules.pop("_ref_from", {})
    ref_attrs = rules.pop("_ref_attrs", {})
    shared = set(rules.pop("_shared_import_id", []))
    redundant_if = rules.pop("_redundant_if", {})
    null_empty: dict[str, list[str]] = rules.pop("_null_empty", {})
    # parents first, so an import ID shared with companions refers to the parent
    parents_first = sorted(
        (imp for imp in imports if imp[0] not in shared), key=lambda imp: imp[0] in ref_from
    )
    refs = reference_map(parents_first, ref_attrs)
    # for `_ref_from` attributes the parent type is known: look it up by (type, ID), so a
    # same-named resource of another type ("prod" cluster, "prod" role) cannot win
    typed_refs = {(t, i): reference_map([(t, n, i)], ref_attrs)[i] for t, n, i in imports}
    replaced_by: dict[str, dict[str, str]] = rules.pop("_replaced_by", {})
    # Line numbers refer to the file as validated, so this runs first.
    redundant = redundant_attrs(text, redundant_if)
    text, report = apply_diagnostics(text, diagnostics, filename, redundant)
    text, by_companion = drop_replaced(text, imports, replaced_by, ref_from)
    gone = {entry.split(" (managed by", 1)[0] for entry in by_companion}
    report["deprecated"] = [
        d for d in report["deprecated"] if f"{d.split(': ', 1)[0]}.{_first_word(d)}" not in gone
    ]
    summary: dict[str, Any] = {
        **report,
        "removed_null": 0,
        "removed_by_rule": by_companion + [f"{a} (redundant)" for a in redundant.values()],
        "references": [],
        "candidates": [],
        "sensitive": [],
    }
    out: list[str] = []
    address: str | None = None
    resource_type = ""
    heredoc: str | None = None
    # One frame per open brace/bracket: (key, is_nested_block). Frames opened by an
    # attribute value (`x = {`, `x = [{`) are expressions, where every key is required.
    stack: list[tuple[str, bool]] = []

    for line in text.splitlines():
        if heredoc:
            out.append(line)
            if line.strip() == heredoc:
                heredoc = None
            continue
        if line.startswith(GENERATED_HEADER):
            continue
        if m := RESOURCE_RE.match(line):
            resource_type, address, stack = m.group(1), f"{m.group(1)}.{m.group(2)}", []
            out.append(line)
            continue
        if address is None or line == "}":
            address = None if line == "}" else address
            out.append(line)
            continue

        in_expression = any(not is_block for _, is_block in stack)
        key: str | None = None
        is_block_header = False
        if (
            stack
            and stack[0][0] in null_empty.get(resource_type, [])
            and line.rstrip().endswith('= ""')
        ):
            line = line.rstrip()[:-2] + "null"  # dropped below when in a nested block
        if attr := ATTR_RE.match(line):
            key, value = attr.group(1), attr.group(2)
            if value.endswith("# sensitive"):
                summary["sensitive"].append(f"{address}.{key}")
                out.append(line)
                continue
            if NULL_RE.match(line) and not in_expression:
                summary["removed_null"] += 1
                continue
            if not stack and value in rules.get(resource_type, {}).get(key, []):
                summary["removed_by_rule"].append(f"{address}.{key}")
                continue
            if (
                not stack
                and region
                and key == "region"
                and resource_type.startswith("aws_")
                and value == f'"{region}"'
            ):
                summary["removed_by_rule"].append(f"{address}.region (provider default)")
                continue
            if h := HEREDOC_RE.search(value):
                heredoc = h.group(1)
                out.append(line)
                continue
        elif BLOCK_RE.match(line.strip()):
            key, is_block_header = line.split()[0], True  # nested block, e.g. `ingress {`

        keys = [k for k, _ in stack] + ([key] if key else [])
        if NO_REF_KEYS.intersection(keys):
            out.append(line)
        else:
            label = ".".join(k for k in keys if k) or "?"

            parent = ref_from.get(resource_type, {}).get(label)

            def replace(
                match: re.Match[str],
                line: str = line,
                label: str = label,
                owner: str = address,
                parent: str | None = parent,
            ) -> str:
                value = match.group(1)
                hit = typed_refs.get((parent, value)) if parent else None
                hit = hit or refs.get(value)
                rest = line[match.end() :].lstrip()
                if hit is None or hit[0] == owner or (rest.startswith("=") and rest[:2] != "=="):
                    return match.group(0)  # no match, self reference, or a map key
                known = parent is not None and hit[0].startswith(f"{parent}.")
                if not known and not id_shaped(value):
                    summary["candidates"].append(f'{owner}.{label}: "{value}" may be {hit[1]}')
                    return match.group(0)
                summary["references"].append(f"{owner}.{label} -> {hit[1]}")
                return hit[1]

            out.append(STRING_RE.sub(replace, line))

        code = _code_only(line)
        balance = sum(code.count(c) for c in "{[") - sum(code.count(c) for c in "}]")
        if balance > 0:
            frame_key = key or (stack[-1][0] if stack else "")
            stack += [(frame_key, is_block_header and balance == 1)] * balance
        elif balance < 0:
            del stack[balance:]

    return "\n".join(out).lstrip("\n") + "\n", summary


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tfimport.cleanup", description=__doc__.split("\n")[0])
    p.add_argument("generated", type=Path, help="file written by -generate-config-out")
    p.add_argument("--imports", type=Path, help="file with import blocks (default: imports.tf)")
    p.add_argument(
        "--diagnostics",
        type=Path,
        help="`terraform validate -json` output, taken after the file was last written",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        help="write here instead of in place; the original stays, so move or delete it "
        "before planning (Terraform would see every resource twice)",
    )
    p.add_argument(
        "--provider-region",
        help='AWS provider region; default: read from provider "aws" in the same directory',
    )
    args = p.parse_args(argv)
    imports_file = args.imports or args.generated.parent / "imports.tf"
    imports = parse_import_blocks(imports_file.read_text()) if imports_file.exists() else []
    diagnostics = load_diagnostics(args.diagnostics) if args.diagnostics else []
    region = args.provider_region or provider_region(
        args.generated.parent, skip=args.generated.name
    )
    cleaned, summary = clean(
        args.generated.read_text(),
        imports,
        diagnostics=diagnostics,
        filename=args.generated.name,
        region=region,
    )
    (args.output or args.generated).write_text(cleaned)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
