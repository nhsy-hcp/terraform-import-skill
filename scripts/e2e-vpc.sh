#!/bin/bash
# Live end-to-end test of the terraform-import skill helpers against a whole VPC.
#
# Creates a VPC with the terraform-aws-modules/vpc module (scripts/e2e-vpc/, own throwaway
# state), then runs the skill's pipeline on it in a separate directory as if it were
# unmanaged. Expects: an import-only plan, a clean plan after applying it, the same
# resources in both states (scripts/e2e_compare.py), no changes for the fixture either,
# and no new import blocks on a second run. A trap destroys everything through the
# fixture's state however the run ends, and fails the run if anything is left.
#
# Mode adopt tests config without state instead: it copies the fixture's .tf files to an
# empty directory, creates a decoy VPC with the same names, tags and CIDRs, and lets
# `match` import everything back to its own address. The decoy must never be picked: the
# VPC itself has to come back as ambiguous, and one --match settles it.
#
# Profiles: core (subnets, internet gateway, network ACLs, default resources) and full
# (adds IPv6, DHCP options, database subnets, flow log with log group, IAM role and policy).
# No NAT gateway; costs cents at most. Needs AWS credentials that can manage VPCs, log
# groups, IAM roles and policies. Not part of test:ci.
# Usage: scripts/e2e-vpc.sh [region] [core|full] [import|adopt]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tfimport="${root}/skills/terraform-import/scripts/tfimport.sh"
region="${1:-${AWS_REGION:-${AWS_DEFAULT_REGION:-eu-west-1}}}"
profile="${2:-core}"
mode="${3:-import}"
run_id="$(date +%Y%m%d%H%M%S)-$(openssl rand -hex 3)"
name="tfimport-e2e-${run_id}"
work="${root}/.tmp/e2e-vpc-${run_id}"
fixture=(terraform -chdir="${work}/fixture")
decoy=(terraform -chdir="${work}/decoy")
# core only: the names that full adds must be unique in the account
decoy_vars=(-var "region=${region}" -var "run_id=${run_id}" -var "profile=core")
fixture_vars=(-var "region=${region}" -var "run_id=${run_id}" -var "profile=${profile}")
tf_dir="${work}/import"
tf=(terraform -chdir="$tf_dir")
imports=0

# shellcheck source=scripts/lib/e2e.sh
source "${root}/scripts/lib/e2e.sh"

# Names of the fixture's resources that still exist (or cannot be checked).
leftovers() {
  local vpcs groups account
  vpcs="$(aws ec2 describe-vpcs --region "$region" --filters "Name=tag:run,Values=${run_id}" \
    --query 'Vpcs[].VpcId' --output text 2>&1)" || vpcs="unknown (${vpcs})"
  [[ -z "$vpcs" ]] || echo "VPC ${vpcs}"
  if [[ "$mode" == adopt ]]; then
    gone aws s3api head-bucket --bucket "$name" || echo "S3 bucket ${name}"
  fi
  [[ "$profile" == full ]] || return 0
  groups="$(aws logs describe-log-groups --region "$region" \
    --log-group-name-prefix "/aws/vpc-flow-log/${name}" \
    --query 'logGroups[].logGroupName' --output text 2>&1)" || groups="unknown (${groups})"
  [[ -z "$groups" ]] || echo "log group ${groups}"
  account="$(aws sts get-caller-identity --query Account --output text)" || account="unknown"
  gone aws iam get-role --role-name "$name" || echo "IAM role ${name}"
  gone aws iam get-policy --policy-arn "arn:aws:iam::${account}:policy/${name}" \
    || echo "IAM policy ${name}"
  gone aws rds describe-db-subnet-groups --region "$region" --db-subnet-group-name "$name" \
    || echo "DB subnet group ${name}"
}

cleanup() {
  local status=$? left
  if [[ -d "${work}/decoy" ]]; then
    log "cleanup: destroy the decoy"
    "${decoy[@]}" destroy -input=false -no-color -auto-approve "${decoy_vars[@]}" \
      >"${work}/decoy-destroy.log" 2>&1 || {
      echo "terraform destroy failed, see ${work}/decoy-destroy.log" >&2
      status=1
    }
  fi
  log "cleanup: destroy the fixture"
  # only the fixture's state destroys; the import directory's state is just left in .tmp
  "${fixture[@]}" destroy -input=false -no-color -auto-approve "${fixture_vars[@]}" \
    >"${work}/destroy.log" 2>&1 || {
    echo "terraform destroy failed, see ${work}/destroy.log" >&2
    status=1
  }
  left="$(leftovers)"
  if [[ -n "$left" ]]; then
    printf 'still exists (destroy with the state in %s):\n%s\n' "${work}/fixture" "$left" >&2
    status=1
  else
    echo "all test resources are gone"
  fi
  [[ $status -eq 0 ]] && echo "PASS (logs in ${work})"
  exit "$status"
}

# The import directory holds the fixture's config and no state: import all of it back.
adopt_existing_config() {
  local vpc_id round report code matched
  vpc_id="$("${fixture[@]}" output -raw vpc_id)"
  cp "${work}"/fixture/{main.tf,extra.tf,.terraform.lock.hcl} "$tf_dir/"
  "${tf[@]}" init -input=false -no-color >"${work}/init.log"
  "$tfimport" mapping "${work}/inventory.json" -o "${work}/mapped.json" 2>"${work}/mapping.log"

  log "gen_imports must refuse to import a second copy"
  if "$tfimport" gen_imports "${work}/mapped.json" --dir "$tf_dir" 2>"${work}/gen.log"; then
    fail "gen_imports wrote duplicates"
  fi
  grep -q 'neither in state nor imported' "${work}/gen.log" || fail "see ${work}/gen.log"

  # run_match <log name> [match flags]: plan, then match; leaves the report in $report
  run_match() {
    local out="$1"
    shift
    report="${work}/${out}.json"
    "${tf[@]}" plan -input=false -no-color -out=match.tfplan "${fixture_vars[@]}" \
      >"${work}/${out}-plan.log" 2>&1 || true
    "${tf[@]}" show -json match.tfplan >"${work}/${out}-plan.json"
    "$tfimport" match "${work}/mapped.json" --plan-json "${work}/${out}-plan.json" \
      --dir "$tf_dir" --decisions "${work}/match-state.json" -o "$report" "$@"
  }
  # field <expression on the report r>
  field() {
    python3 -c 'import json, sys; r = json.load(open(sys.argv[1])); print(eval(sys.argv[2]))' \
      "$report" "$1"
  }

  log "round 0: the VPC must be ambiguous, because of the decoy"
  run_match round-0
  [[ "$(field '[len(e["candidates"]) for e in r["ambiguous"] if e["tf_type"] == "aws_vpc"]')" == "[2]" ]] \
    || fail "the two VPCs were not reported as ambiguous, see ${report}"

  for round in 1 2 3 4 5 6; do
    log "round ${round}"
    if [[ "$round" -eq 1 ]]; then
      run_match "round-${round}" --match "module.vpc.aws_vpc.this[0]=${vpc_id}"
    else
      run_match "round-${round}"
    fi
    [[ "$(field 'r["finished"]')" == True ]] && break
    code="$(field 'r["approval"] or ""')"
    [[ -n "$code" ]] || fail "stuck in round ${round}, see ${report}"
    "$tfimport" match "${work}/mapped.json" --plan-json "${work}/round-${round}-plan.json" \
      --dir "$tf_dir" --decisions "${work}/match-state.json" --write "$code"
  done
  [[ "$(field 'r["finished"]')" == True ]] || fail "not finished after ${round} rounds, see ${report}"

  log "the plan must only import"
  "${tf[@]}" plan -input=false -no-color -out=import.tfplan "${fixture_vars[@]}" \
    >"${work}/plan.log" 2>&1 || fail "plan failed, see ${work}/plan.log"
  "${tf[@]}" show -json import.tfplan >"${work}/plan.json"
  grep -E '^Plan:' "${work}/plan.log"
  python3 "${root}/scripts/e2e_compare.py" --plan "${work}/fixture-state.json" "${work}/plan.json" \
    || fail "the plan does more than import, see ${work}/plan.log"

  log "apply the saved plan: same resources at the same addresses, then nothing to change"
  "${tf[@]}" apply -input=false -no-color import.tfplan >"${work}/apply.log" 2>&1 \
    || fail "apply failed, see ${work}/apply.log"
  "${tf[@]}" show -json >"${work}/import-state.json"
  python3 "${root}/scripts/e2e_compare.py" --addresses "${work}/fixture-state.json" \
    "${work}/import-state.json" || fail "the recovered state differs from the fixture's"
  "${tf[@]}" plan -input=false -no-color -detailed-exitcode "${fixture_vars[@]}" \
    >"${work}/plan-after.log" 2>&1 || fail "plan after import shows changes, see ${work}/plan-after.log"
  matched="$("${tf[@]}" state list | grep -vc '\bdata\.')"
  echo "recovered ${matched} resources"

  log "neither the fixture nor the decoy may have changed"
  "${fixture[@]}" plan -input=false -no-color -detailed-exitcode "${fixture_vars[@]}" \
    >"${work}/fixture-plan.log" 2>&1 || fail "fixture plan shows changes, see ${work}/fixture-plan.log"
  "${decoy[@]}" plan -input=false -no-color -detailed-exitcode "${decoy_vars[@]}" \
    >"${work}/decoy-plan.log" 2>&1 || fail "decoy plan shows changes, see ${work}/decoy-plan.log"
}

[[ "$profile" == core || "$profile" == full ]] || fail "profile must be core or full"
[[ "$mode" == import || "$mode" == adopt ]] || fail "mode must be import or adopt"
require_tools aws terraform python3 openssl
account="$(aws sts get-caller-identity --query Account --output text)" || fail "no AWS credentials"
vpc_count="$(aws ec2 describe-vpcs --region "$region" --query 'length(Vpcs)' --output text)"
vpc_quota="$(aws service-quotas get-service-quota --region "$region" --service-code vpc \
  --quota-code L-F678F1CE --query 'Quota.Value' --output text 2>/dev/null || echo 5)"
needed=1
[[ "$mode" == import ]] || needed=2
[[ $((vpc_count + needed)) -le "${vpc_quota%.*}" ]] \
  || fail "no room for ${needed} more VPC(s) in ${region} (${vpc_count} of ${vpc_quota%.*} used)"
log "account ${account}, region ${region}, profile ${profile}, mode ${mode}, VPC ${name}"

mkdir -p "${work}/fixture" "$tf_dir"
cp "${root}/scripts/e2e-vpc/main.tf" "${work}/fixture/"
[[ "$mode" == import ]] || cp "${root}/scripts/e2e-vpc/adopt/extra.tf" "${work}/fixture/"
"${fixture[@]}" init -input=false -no-color >"${work}/fixture-init.log"
trap cleanup EXIT

if [[ "$mode" == adopt ]]; then
  log "create the decoy VPC: same names, tags and CIDRs"
  mkdir -p "${work}/decoy"
  cp "${root}/scripts/e2e-vpc/main.tf" "${work}/fixture/.terraform.lock.hcl" "${work}/decoy/"
  "${decoy[@]}" init -input=false -no-color >"${work}/decoy-init.log"
  "${decoy[@]}" apply -input=false -no-color -auto-approve "${decoy_vars[@]}" \
    >"${work}/decoy-apply.log" 2>&1 || fail "decoy apply failed, see ${work}/decoy-apply.log"
  "${decoy[@]}" show -json >"${work}/decoy-state.json"
fi

log "create the fixture VPC with terraform-aws-modules/vpc"
"${fixture[@]}" apply -input=false -no-color -auto-approve "${fixture_vars[@]}" \
  >"${work}/fixture-apply.log" 2>&1 || fail "fixture apply failed, see ${work}/fixture-apply.log"
"${fixture[@]}" show -json >"${work}/fixture-state.json"
states=("${work}/fixture-state.json")
[[ "$mode" == import ]] || states+=("${work}/decoy-state.json")
tagged="$(PYTHONPATH="${root}/scripts" python3 -c '
import json, sys
from e2e_compare import managed
print(sum((r["values"].get("tags") or {}).get("run") == sys.argv[1]
          for path in sys.argv[2:]
          for r in managed(json.load(open(path))["values"]["root_module"])))
' "$run_id" "${states[@]}")"

[[ "$mode" == adopt ]] || preflight_import "$region" 'aws=hashicorp/aws:~> 6.75'

log "discover by tag until all ${tagged} tagged resources are listed (up to 2 minutes)"
found=0
deadline=$((SECONDS + 120))
while true; do
  "$tfimport" discover aws --region "$region" --tag "run=${run_id}" -o "${work}/inventory.json" \
    2>"${work}/discover.log" || fail "discovery failed, see ${work}/discover.log"
  found="$(python3 -c '
import json, sys
print(sum(r["tags"].get("run") == sys.argv[2] for r in json.load(open(sys.argv[1]))))
' "${work}/inventory.json" "$run_id")"
  [[ "$found" -ge "$tagged" || $SECONDS -ge $deadline ]] && break
  sleep 5
done
cat "${work}/discover.log"
# not fatal here: the comparison below names what is missing
[[ "$found" -ge "$tagged" ]] || echo "warning: found ${found} of ${tagged} tagged resources" >&2

if [[ "$mode" == adopt ]]; then
  adopt_existing_config
  exit 0
fi

map_and_write_imports
generate_and_clean
plan_and_apply_imports

log "the imported state must match the fixture's"
"${tf[@]}" show -json >"${work}/import-state.json"
python3 "${root}/scripts/e2e_compare.py" "${work}/fixture-state.json" "${work}/import-state.json" \
  || fail "the import is incomplete or has the wrong resources"

log "the fixture must plan clean too (the import changed nothing)"
"${fixture[@]}" plan -input=false -no-color -detailed-exitcode "${fixture_vars[@]}" \
  >"${work}/fixture-plan.log" 2>&1 || fail "fixture plan shows changes, see ${work}/fixture-plan.log"

log "a second run must find nothing new to import"
# without imports.tf, so only the state tells gen_imports what is already managed
mv "${tf_dir}/imports.tf" "${work}/imports.tf"
"${tf[@]}" show -json | "$tfimport" gen_imports "${work}/mapped.json" --dir "$tf_dir" \
  --state-json - >"${work}/gen-again.json"
again="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["imports"])' "${work}/gen-again.json")"
[[ "$again" -eq 0 ]] || fail "second run would import ${again} resources again, see ${tf_dir}/imports.tf"
