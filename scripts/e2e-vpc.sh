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
# Profiles: core (subnets, internet gateway, network ACLs, default resources) and full
# (adds IPv6, DHCP options, database subnets, flow log with log group, IAM role and policy).
# No NAT gateway; costs cents at most. Needs AWS credentials that can manage VPCs, log
# groups, IAM roles and policies. Not part of test:ci.
# Usage: scripts/e2e-vpc.sh [region] [core|full]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tfimport="${root}/skills/terraform-import/scripts/tfimport.sh"
region="${1:-${AWS_REGION:-${AWS_DEFAULT_REGION:-eu-west-1}}}"
profile="${2:-core}"
run_id="$(date +%Y%m%d%H%M%S)-$(openssl rand -hex 3)"
name="tfimport-e2e-${run_id}"
work="${root}/.tmp/e2e-vpc-${run_id}"
fixture=(terraform -chdir="${work}/fixture")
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

[[ "$profile" == core || "$profile" == full ]] || fail "profile must be core or full"
require_tools aws terraform python3 openssl
account="$(aws sts get-caller-identity --query Account --output text)" || fail "no AWS credentials"
vpc_count="$(aws ec2 describe-vpcs --region "$region" --query 'length(Vpcs)' --output text)"
vpc_quota="$(aws service-quotas get-service-quota --region "$region" --service-code vpc \
  --quota-code L-F678F1CE --query 'Quota.Value' --output text 2>/dev/null || echo 5)"
[[ "$vpc_count" -lt "${vpc_quota%.*}" ]] \
  || fail "no room for another VPC in ${region} (${vpc_count} of ${vpc_quota%.*} used)"
log "account ${account}, region ${region}, profile ${profile}, VPC ${name}"

mkdir -p "${work}/fixture" "$tf_dir"
cp "${root}/scripts/e2e-vpc/main.tf" "${work}/fixture/"
"${fixture[@]}" init -input=false -no-color >"${work}/fixture-init.log"
trap cleanup EXIT

log "create the fixture VPC with terraform-aws-modules/vpc"
"${fixture[@]}" apply -input=false -no-color -auto-approve "${fixture_vars[@]}" \
  >"${work}/fixture-apply.log" 2>&1 || fail "fixture apply failed, see ${work}/fixture-apply.log"
"${fixture[@]}" show -json >"${work}/fixture-state.json"
tagged="$(PYTHONPATH="${root}/scripts" python3 -c '
import json, sys
from e2e_compare import managed
root = json.load(open(sys.argv[1]))["values"]["root_module"]
print(sum((r["values"].get("tags") or {}).get("run") == sys.argv[2] for r in managed(root)))
' "${work}/fixture-state.json" "$run_id")"

preflight_import "$region" 'aws=hashicorp/aws:~> 6.75'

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
