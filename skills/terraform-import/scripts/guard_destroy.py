#!/usr/bin/env python3
"""PreToolUse hook: block Terraform commands that can destroy or duplicate resources.

Reads the hook input (JSON with tool_input.command and cwd) on stdin. Denies:
- `terraform destroy` (also `tofu`, `terragrunt`), `apply -destroy`, `apply -replace=...`
- `terraform apply` without a saved plan file: what it would do is unknown until it runs
- `terraform apply <plan>` when `terraform show -json <plan>` lists any delete or
  replace, or cannot be read
- `terraform apply <plan>` when the plan imports resources and also creates some: a create
  next to an import usually means a resource that exists already was not matched
Everything else is allowed (no output, exit 0), including `plan -destroy`, which only
reads. A command the tokenizer cannot parse is denied if it mentions destroy. It guards
the commands Claude runs itself; a script or Makefile that calls terraform internally
is not inspected. It is a safety net: a plan that only creates is allowed.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

BINARIES = {"terraform", "tofu", "terragrunt"}
WRAPPERS = {"sudo", "env", "time", "command", "exec", "nohup", "nice", "xargs"}
SEPARATORS = {";", "&&", "||", "|", "&", "\n", "(", ")"}
ASSIGNMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Belt and braces for shapes the tokenizer cannot follow ($(...), eval, odd quoting).
RAW_DESTROY_RE = re.compile(
    r"\b(?:terraform|tofu|terragrunt)\b[^;&|\n]*?(?:\bdestroy\b|-destroy\b)"
)


def segments(command: str) -> Iterator[list[str]]:
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    current: list[str] = []
    for token in lexer:
        if token in SEPARATORS or set(token) <= set(";&|()\n"):
            if current:
                yield current
            current = []
        else:
            current.append(token)
    if current:
        yield current


def read_plan(binary: str, plan: str, chdir: str | None, cwd: Path) -> list[dict] | str:
    """`resource_changes` of the saved plan, or an error message."""
    cmd = [binary] + ([f"-chdir={chdir}"] if chdir else []) + ["show", "-json", plan]
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)
        data = json.loads(proc.stdout) if proc.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        data = None
    if not isinstance(data, dict) or "format_version" not in data:
        return f"could not read saved plan {plan!r} with `terraform show -json`"
    return data.get("resource_changes") or []


def addresses(changes: list[dict], action: str) -> list[str]:
    return [
        rc.get("address", "?")
        for rc in changes
        if action in (rc.get("change") or {}).get("actions", [])
    ]


def check_terraform(binary: str, args: list[str], cwd: Path) -> str | None:
    """Deny reason for one terraform invocation (args after the binary), or None."""
    chdir, i = None, 0
    while i < len(args) and args[i].startswith("-"):
        if args[i].startswith("-chdir="):
            chdir = args[i].split("=", 1)[1]
        i += 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1 :]
    if sub == "destroy":
        return "`terraform destroy` is blocked by the terraform-import skill"
    if sub != "apply":
        return None
    flags = [a for a in rest if a.startswith("-")]
    if any(f.lstrip("-") == "destroy" or f.lstrip("-").startswith("destroy=") for f in flags):
        return "`terraform apply -destroy` is blocked by the terraform-import skill"
    if any(f.lstrip("-").startswith("replace") for f in flags):
        return "`terraform apply -replace` destroys and recreates a resource; it is blocked"
    positional = [a for a in rest if not a.startswith("-")]
    if not positional:
        return (
            "plain `terraform apply` is blocked: save a plan with `plan -out=<file>`, show it, "
            "and apply that file once it has no deletes"
        )
    changes = read_plan(binary, positional[-1], chdir, cwd)
    if isinstance(changes, str):
        return f"{changes}; apply is blocked until the plan can be checked for deletes"
    if deletes := addresses(changes, "delete"):
        return "the saved plan deletes or replaces " + ", ".join(deletes) + "; apply is blocked"
    imports = any((rc.get("change") or {}).get("importing") for rc in changes)
    if imports and (creates := addresses(changes, "create")):
        return (
            "the saved plan imports resources but also creates "
            + ", ".join(creates)
            + ", which may already exist; apply is blocked"
        )
    return None


def check(command: str, cwd: Path, depth: int = 0) -> str | None:
    try:
        parts = list(segments(command))
    except ValueError:
        parts = []
        if RAW_DESTROY_RE.search(command):
            return "unparseable command mentioning terraform destroy is blocked"
    for words in parts:
        while words and (ASSIGNMENT_RE.match(words[0]) or words[0] in WRAPPERS):
            words = words[1:]
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            cwd = (cwd / os.path.expanduser(words[1])).resolve()
            continue
        if Path(words[0]).name in BINARIES and (
            reason := check_terraform(words[0], words[1:], cwd)
        ):
            return reason
        # bash -c "terraform destroy", sh -c '...', eval "..."
        for word in words[1:]:
            nested = depth < 3 and " " in word and any(b in word for b in BINARIES)
            if nested and (reason := check(word, cwd, depth + 1)):
                return reason
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if event.get("tool_name") != "Bash":
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    if not any(b in command for b in BINARIES):
        return 0
    reason = check(command, Path(event.get("cwd") or os.getcwd()))
    if reason:
        json.dump(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason
                    + ". Do not work around this; give the user the command to run themselves.",
                }
            },
            sys.stdout,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
