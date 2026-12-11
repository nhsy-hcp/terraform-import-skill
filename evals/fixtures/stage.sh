#!/bin/bash
# Scaffold for eval cases: copy one fixture set into the run's working directory
# (the agent's cwd). Usage: stage.sh <fixture-name>, where the set lives in
# evals/fixtures/<fixture-name>/ and may contain dot-folders such as .tmp/.
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <fixture-name>" >&2
  exit 2
fi

here="$(cd "$(dirname "$(realpath "${BASH_SOURCE[0]}")")" && pwd)"
src="${here}/$1"
[[ -d "$src" ]] || { echo "no fixture set: $src" >&2; exit 1; }

cp -R "$src"/. .
# keep staged work files out of any git status in the run directory
mkdir -p .tmp
echo '*' >.tmp/.gitignore
