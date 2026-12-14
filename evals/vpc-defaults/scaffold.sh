#!/bin/bash
# Stage evals/fixtures/vpc-defaults/ into the run's working directory.
set -euo pipefail
exec bash "$(dirname "$(realpath "${BASH_SOURCE[0]}")")/../fixtures/stage.sh" vpc-defaults
