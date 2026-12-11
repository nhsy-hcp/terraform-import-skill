#!/bin/bash
set -euo pipefail

# Required for development; cloud CLIs are only needed when running the skill.
required=(uv python3 pre-commit ruff shellcheck gitleaks terraform zip claude)
optional=(aws gcloud az)
missing=0

for bin in "${required[@]}"; do
  if ! command -v "$bin" >/dev/null 2>&1; then
    echo "missing required tool: $bin" >&2
    missing=1
  fi
done

for bin in "${optional[@]}"; do
  command -v "$bin" >/dev/null 2>&1 || echo "note: optional cloud CLI not found: $bin"
done

if command -v python3 >/dev/null 2>&1 && ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "python3 >= 3.11 required (found: $(python3 --version 2>&1))" >&2
  missing=1
fi

if command -v terraform >/dev/null 2>&1; then
  tf_version="$(terraform version -json | python3 -c 'import json, sys; print(json.load(sys.stdin)["terraform_version"])')"
  if ! python3 -c 'import sys; v = tuple(int(x) for x in sys.argv[1].split("-")[0].split(".")[:2]); sys.exit(v < (1, 5))' "$tf_version"; then
    echo "terraform >= 1.5 required (found: ${tf_version})" >&2
    missing=1
  fi
fi

exit "$missing"
