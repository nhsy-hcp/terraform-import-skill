#!/bin/bash
# Stage evals/fixtures/review-mapped/ into the run's working directory.
set -euo pipefail
exec bash "$(dirname "$(realpath "${BASH_SOURCE[0]}")")/../fixtures/stage.sh" review-mapped
