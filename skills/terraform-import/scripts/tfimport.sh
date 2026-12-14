#!/bin/bash
# Run a tfimport helper with only python3 (no install step):
#   scripts/tfimport.sh discover aws --region eu-west-1 -o .tmp/inventory.json
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "usage: $0 {discover|mapping|match|gen_imports|cleanup|backend} [args...]" >&2
  exit 2
fi

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  echo "tfimport needs python3 >= 3.11 (found: $(python3 --version 2>&1 || echo none))" >&2
  exit 1
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
module="$1"
shift
PYTHONPATH="${script_dir}${PYTHONPATH:+:${PYTHONPATH}}" exec python3 -m "tfimport.${module}" "$@"
