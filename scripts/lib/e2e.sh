#!/bin/bash
# Shared by scripts/e2e-*.sh: helpers and the skill pipeline, run against live resources.
# Source it after setting:
#   tfimport  path to the skill's tfimport.sh
#   work      log directory of this run
#   tf        array: terraform -chdir=<directory that receives the imports>
#   tf_dir    that directory
# shellcheck disable=SC2154  # set by the sourcing script

log() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nFAIL: %s\n' "$*" >&2; exit 1; }

require_tools() {
  local bin
  for bin in "$@"; do
    command -v "$bin" >/dev/null || fail "missing $bin"
  done
}

# Exit status 0 when the object is gone; a not-found error counts as gone, any other
# error (expired credentials, throttling) does not.
gone() {
  local out
  if out="$("$@" 2>&1)"; then
    return 1
  fi
  # (404), not 404: names in the message hold a timestamp, which can contain 404
  grep -qiE '\(404\)|Not ?Found|NoSuchEntity|does not exist' <<<"$out"
}

# preflight_import <region> <provider spec>
preflight_import() {
  log "preflight: scaffold local state"
  "$tfimport" backend scaffold "$tf_dir" --provider "$2"
  printf 'provider "aws" {\n  region = "%s"\n}\n' "$1" >"${tf_dir}/providers.tf"
  "${tf[@]}" init -input=false -no-color >"${work}/init.log"
}

# Sets `imports` to the number of import blocks written.
map_and_write_imports() {
  log "map and write import blocks"
  "$tfimport" mapping "${work}/inventory.json" -o "${work}/mapped.json"
  "$tfimport" gen_imports "${work}/mapped.json" --dir "$tf_dir" >/dev/null
  imports="$(grep -c '^import {' "${tf_dir}/imports.tf")"
}

generate_and_clean() {
  log "generate config (a failing plan here is expected)"
  "${tf[@]}" plan -input=false -no-color -generate-config-out=generated.tf \
    >"${work}/plan-gen.log" 2>&1 || true
  [[ -f "${tf_dir}/generated.tf" ]] || fail "generated.tf not written, see ${work}/plan-gen.log"
  cp "${tf_dir}/generated.tf" "${work}/generated-raw.tf"

  log "validate + cleanup until validate passes"
  local valid=false round
  for round in 1 2 3; do
    "${tf[@]}" validate -json >"${work}/validate-${round}.json" || true
    if python3 -c 'import json, sys; sys.exit(0 if json.load(open(sys.argv[1]))["valid"] else 1)' \
      "${work}/validate-${round}.json"; then
      valid=true
      break
    fi
    "$tfimport" cleanup "${tf_dir}/generated.tf" --imports "${tf_dir}/imports.tf" \
      --diagnostics "${work}/validate-${round}.json" >"${work}/cleanup-${round}.json"
  done
  [[ "$valid" == true ]] || fail "config still invalid after 3 rounds, see ${work}/validate-*.json"
}

plan_and_apply_imports() {
  log "plan must show only imports"
  "${tf[@]}" plan -input=false -no-color -out=import.tfplan >"${work}/plan.log" 2>&1 \
    || fail "plan failed, see ${work}/plan.log"
  grep -qE "^Plan: ${imports} to import, 0 to add, 0 to change, 0 to destroy\." "${work}/plan.log" \
    || fail "plan is not import-only: $(grep -E '^Plan:' "${work}/plan.log" || echo 'no Plan line')"

  log "apply the saved plan, then a fresh plan must be clean"
  "${tf[@]}" apply -input=false -no-color import.tfplan >"${work}/apply.log" 2>&1 || fail "apply failed"
  rm -f "${tf_dir}/import.tfplan"
  "${tf[@]}" plan -input=false -no-color -detailed-exitcode >"${work}/plan-after.log" 2>&1 \
    || fail "plan after import shows changes (exit $?), see ${work}/plan-after.log"
}
