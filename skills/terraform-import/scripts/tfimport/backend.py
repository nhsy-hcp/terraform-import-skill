"""Inspect a Terraform directory: backend, required providers, existing resources.

Usage:
    python3 -m tfimport.backend detect path/to/tf-dir
    python3 -m tfimport.backend scaffold path/to/tf-dir --provider 'aws=hashicorp/aws:~> 6.0'

Quote --provider values: `>` and `~` are special in the shell.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

BACKEND_RE = re.compile(r'^\s*backend\s+"([\w-]+)"\s*\{', re.M)
CLOUD_RE = re.compile(r"^\s*cloud\s*\{", re.M)
RESOURCE_RE = re.compile(r'^resource\s+"([\w-]+)"\s+"([\w-]+)"', re.M)
MODULE_RE = re.compile(r'^module\s+"([\w-]+)"', re.M)
ENTRY_RE = re.compile(r"^\s*([\w-]+)\s*=\s*\{", re.M)
LEGACY_ENTRY_RE = re.compile(r'^\s*([\w-]+)\s*=\s*"([^"]*)"', re.M)
KV_RE = re.compile(r'([\w-]+)\s*=\s*"([^"]*)"')
IMPORT_BLOCK_RE = re.compile(r"^import\s*\{(.*?)^\}", re.M | re.S)
# [0] or ["key"]; a quoted key may hold `]` and escaped quotes
INDEX = r'(?:\[(?:"(?:[^"\\]|\\.)*"|[^\]"]*)\])?'
TO_RE = re.compile(
    rf"^\s*to\s*=\s*((?:module\.[\w-]+{INDEX}\.)*)([\w-]+)\.([\w-]+{INDEX})\s*(?:(?:#|//).*)?$",
    re.M,
)
ID_RE = re.compile(r'^\s*id\s*=\s*"((?:[^"\\]|\\.)*)"\s*(?:(?:#|//).*)?$', re.M)
VERSION_PART_RE = re.compile(r"^(?:~>|>=|<=|!=|=|>|<)?\s*\d+(?:\.\d+){0,2}(?:-[0-9A-Za-z.-]+)?$")
SOURCE_RE = re.compile(r"^[\w.-]+(?:/[\w.-]+){1,2}$")
HCL_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}


def unescape_hcl(value: str) -> str:
    out, i = [], 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value) and value[i + 1] in HCL_ESCAPES:
            out.append(HCL_ESCAPES[value[i + 1]])
            i += 2
        elif value.startswith(("$${", "%%{"), i):
            out.append(value[i + 1 : i + 3])
            i += 3
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def iter_import_blocks(text: str) -> list[tuple[str, str, str, str]]:
    """(module_prefix, tf_type, tf_name, import_id) per import block with a literal id.

    module_prefix is "" for root-module targets, e.g. "module.net." otherwise;
    tf_name keeps any index, e.g. `a["k"]`.
    """
    blocks = []
    for body in IMPORT_BLOCK_RE.findall(text):
        to, ident = TO_RE.search(body), ID_RE.search(body)
        if to and ident:
            blocks.append((to.group(1), to.group(2), to.group(3), unescape_hcl(ident.group(1))))
    return blocks


def parse_import_blocks(text: str) -> list[tuple[str, str, str]]:
    """(tf_type, tf_name, import_id) for root-module import blocks."""
    return [(t, n, i) for mod, t, n, i in iter_import_blocks(text) if not mod]


def _block_body(text: str, start: int) -> str:
    """Return the text between the brace at/after `start` and its matching close brace."""
    open_at = text.index("{", start)
    depth = 0
    for i in range(open_at, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[open_at + 1 : i]
    return text[open_at + 1 :]


def parse_required_providers(text: str) -> dict[str, dict[str, str]]:
    providers: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"required_providers\s*\{", text):
        body = _block_body(text, m.start())
        for entry in LEGACY_ENTRY_RE.finditer(body):  # pre-0.13 style: aws = "~> 3.0"
            providers[entry.group(1)] = {"version": entry.group(2)}
        for entry in ENTRY_RE.finditer(body):
            providers[entry.group(1)] = dict(KV_RE.findall(_block_body(body, entry.start())))
    return providers


def detect(directory: Path) -> dict[str, Any]:
    files = sorted(directory.glob("*.tf"))
    backend, backend_file = None, None
    providers: dict[str, dict[str, str]] = {}
    resources: list[str] = []
    modules: list[str] = []
    import_targets: list[str] = []
    for path in files:
        text = path.read_text()
        if m := BACKEND_RE.search(text):
            backend, backend_file = m.group(1), path.name
        elif CLOUD_RE.search(text) and "terraform" in text:
            backend, backend_file = "cloud", path.name
        providers.update(parse_required_providers(text))
        resources += [f"{t}.{n}" for t, n in RESOURCE_RE.findall(text)]
        modules += MODULE_RE.findall(text)
        import_targets += [f"{m}{t}.{n}" for m, t, n, _ in iter_import_blocks(text)]
    return {
        "directory": str(directory),
        "tf_files": [p.name for p in files],
        "backend": backend or "local",
        "backend_declared": backend is not None,
        "backend_file": backend_file,
        "required_providers": providers,
        "resources": sorted(resources),
        "modules": sorted(modules),
        "import_targets": sorted(import_targets),
        "initialized": (directory / ".terraform").is_dir(),
    }


def render_terraform_tf(providers: dict[str, tuple[str, str]], min_tf: str = "1.5.0") -> str:
    lines = ["terraform {", f'  required_version = ">= {min_tf}"', "", "  required_providers {"]
    for name in sorted(providers):
        source, version = providers[name]
        lines += [
            f"    {name} = {{",
            f'      source  = "{source}"',
            f'      version = "{version}"',
            "    }",
        ]
    return "\n".join(lines + ["  }", "}", ""])


def parse_provider_arg(value: str) -> tuple[str, tuple[str, str]]:
    """aws=hashicorp/aws:~>6.0 -> ("aws", ("hashicorp/aws", "~> 6.0"))."""
    name, _, rest = value.partition("=")
    source, _, version = rest.partition(":")
    parts = [p.strip() for p in version.split(",")]
    if not (name and SOURCE_RE.match(source) and all(VERSION_PART_RE.match(p) for p in parts)):
        raise argparse.ArgumentTypeError(
            f"expected NAME=SOURCE:VERSION like 'aws=hashicorp/aws:~> 6.0', got {value!r} "
            "(quote the argument so the shell keeps > and ~)"
        )
    parts = [re.sub(r"^(~>|>=|<=|!=|=|>|<)\s*", r"\1 ", p) for p in parts]
    return name, (source, ", ".join(parts))


def scaffold(directory: Path, providers: dict[str, tuple[str, str]]) -> Path | None:
    """Write terraform.tf (local state) only when no required_providers exist yet."""
    info = detect(directory)
    if info["required_providers"]:
        return None
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "terraform.tf"
    if target.exists():
        raise SystemExit(f"{target} exists but declares no required_providers; edit it by hand")
    target.write_text(render_terraform_tf(providers))
    return target


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tfimport.backend", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect", help="print backend/providers/resources as JSON")
    d.add_argument("directory", type=Path)
    s = sub.add_parser("scaffold", help="write terraform.tf if the dir has no providers")
    s.add_argument("directory", type=Path)
    s.add_argument("--provider", action="append", required=True, type=parse_provider_arg)
    args = p.parse_args(argv)
    if args.cmd == "detect":
        print(json.dumps(detect(args.directory), indent=2))
    else:
        written = scaffold(args.directory, dict(args.provider))
        print(f"wrote {written}" if written else "providers already declared; nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
