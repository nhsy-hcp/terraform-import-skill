#!/bin/bash
# Stage evals/fixtures/existing-config-no-state/ into the run's working directory.
set -euo pipefail
exec bash "$(dirname "$(realpath "${BASH_SOURCE[0]}")")/../fixtures/stage.sh" existing-config-no-state
