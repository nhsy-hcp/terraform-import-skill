#!/bin/bash
# Package the skill folder as dist/terraform-import.zip (no caches, no tests).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="${root}/dist/terraform-import.zip"

mkdir -p "${root}/dist"
rm -f "$out"
cd "$root"
(cd skills && zip -qr "$out" terraform-import -x '*/__pycache__/*' '*.pyc' '*/.DS_Store')
echo "built ${out}"
