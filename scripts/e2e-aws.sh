#!/bin/bash
# Live end-to-end test of the terraform-import skill helpers against AWS.
#
# Creates, with the AWS CLI (so they start unmanaged): a tagged S3 bucket; a tagged
# security group in the default VPC with one ingress rule; a tagged IAM role with one
# attached AWS-managed policy and one inline policy. Runs the skill's pipeline
# (discover -> mapping -> gen_imports -> generate config -> validate/cleanup loop) and
# expects 11 imports: the bucket and its 4 companion settings resources, the group and
# its 2 rules (the ingress rule and AWS's default egress rule), the role, its policy
# attachment and its inline policy. Checks the plan shows only imports, applies the
# saved plan, checks a fresh plan is clean, then destroys everything through Terraform.
# A trap deletes what is left however the run ends, and fails the run if it cannot.
#
# Costs a few cents at most and needs AWS credentials that can create and delete S3
# buckets, security groups and IAM roles. Not part of test:ci.
# Usage: scripts/e2e-aws.sh [region]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tfimport="${root}/skills/terraform-import/scripts/tfimport.sh"
region="${1:-${AWS_REGION:-${AWS_DEFAULT_REGION:-eu-west-1}}}"
run_id="$(date +%Y%m%d%H%M%S)-$(openssl rand -hex 3)"
bucket="tfimport-e2e-${run_id}"
sg_id=""
role="$bucket"
role_created=false
policy_arn="arn:aws:iam::aws:policy/AmazonS3ReadOnlyAccess"
work="${root}/.tmp/e2e-aws-${run_id}"
tf=(terraform -chdir="${work}/tf")

log() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nFAIL: %s\n' "$*" >&2; exit 1; }

# Exit status 0 when the object is gone; a not-found error counts as gone, any other
# error (expired credentials, throttling) does not.
gone() {
  local out
  if out="$("$@" 2>&1)"; then
    return 1
  fi
  grep -qiE '404|Not ?Found|NoSuchEntity|InvalidGroup\.NotFound|does not exist' <<<"$out"
}

cleanup() {
  local status=$?
  log "cleanup"
  local managed=""
  [[ -f "${work}/tf/terraform.tfstate" ]] && managed="$("${tf[@]}" state list 2>/dev/null || true)"
  if [[ -n "$managed" ]]; then
    "${tf[@]}" destroy -input=false -no-color -auto-approve >"${work}/destroy.log" 2>&1 \
      || echo "terraform destroy failed, see ${work}/destroy.log" >&2
  fi
  if [[ "$role_created" == true ]] && ! gone aws iam get-role --role-name "$role"; then
    aws iam detach-role-policy --role-name "$role" --policy-arn "$policy_arn" 2>/dev/null || true
    aws iam delete-role-policy --role-name "$role" --policy-name read-own-bucket 2>/dev/null || true
    aws iam delete-role --role-name "$role" || true
  fi
  if [[ -n "$sg_id" ]] && ! gone aws ec2 describe-security-groups --group-ids "$sg_id" --region "$region"; then
    aws ec2 delete-security-group --group-id "$sg_id" --region "$region" || true
  fi
  if ! gone aws s3api head-bucket --bucket "$bucket"; then
    aws s3api delete-bucket --bucket "$bucket" --region "$region" || true
  fi
  local leftover=()
  [[ "$role_created" == true ]] && ! gone aws iam get-role --role-name "$role" && leftover+=("IAM role ${role}")
  [[ -n "$sg_id" ]] && ! gone aws ec2 describe-security-groups --group-ids "$sg_id" --region "$region" \
    && leftover+=("security group ${sg_id}")
  ! gone aws s3api head-bucket --bucket "$bucket" && leftover+=("bucket ${bucket}")
  if [[ ${#leftover[@]} -gt 0 ]]; then
    echo "still exists (delete by hand): ${leftover[*]}" >&2
    status=1
  else
    echo "all test resources are gone"
  fi
  [[ $status -eq 0 ]] && echo "PASS (logs in ${work})"
  exit "$status"
}

for bin in aws terraform python3 openssl; do
  command -v "$bin" >/dev/null || fail "missing $bin"
done
account="$(aws sts get-caller-identity --query Account --output text)" || fail "no AWS credentials"
log "account ${account}, region ${region}, bucket ${bucket}"

mkdir -p "${work}/tf"
trap cleanup EXIT

log "create an unmanaged, tagged bucket"
create=(aws s3api create-bucket --bucket "$bucket" --region "$region")
[[ "$region" == "us-east-1" ]] || create+=(--create-bucket-configuration "LocationConstraint=${region}")
"${create[@]}" >/dev/null
aws s3api put-bucket-tagging --bucket "$bucket" \
  --tagging "TagSet=[{Key=purpose,Value=tfimport-e2e},{Key=run,Value=${run_id}}]"

log "create an unmanaged, tagged security group with one ingress rule"
vpc="$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --region "$region" \
  --query 'Vpcs[0].VpcId' --output text)"
[[ "$vpc" == vpc-* ]] || fail "no default VPC in ${region}"
sg_id="$(aws ec2 create-security-group --group-name "$bucket" --description "tfimport e2e" \
  --vpc-id "$vpc" --region "$region" --query GroupId --output text \
  --tag-specifications "ResourceType=security-group,Tags=[{Key=Name,Value=${bucket}},{Key=run,Value=${run_id}}]")"
aws ec2 authorize-security-group-ingress --group-id "$sg_id" --region "$region" \
  --protocol tcp --port 443 --cidr 10.0.0.0/8 >/dev/null

log "create an unmanaged, tagged IAM role with an attached and an inline policy"
aws iam create-role --role-name "$role" --tags "Key=run,Value=${run_id}" \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}' \
  >/dev/null
role_created=true
aws iam attach-role-policy --role-name "$role" --policy-arn "$policy_arn"
aws iam put-role-policy --role-name "$role" --policy-name read-own-bucket \
  --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"s3:GetObject\",\"Resource\":\"arn:aws:s3:::${bucket}/*\"}]}"

log "preflight: scaffold local state"
"$tfimport" backend scaffold "${work}/tf" --provider 'aws=hashicorp/aws:~> 6.0'
printf 'provider "aws" {\n  region = "%s"\n}\n' "$region" >"${work}/tf/providers.tf"
"${tf[@]}" init -input=false -no-color >"${work}/init.log"

log "discover by tag (the tagging API is eventually consistent: retry for up to 2 minutes)"
for _ in $(seq 1 24); do
  "$tfimport" discover aws --region "$region" --tag "run=${run_id}" -o "${work}/inventory.json" 2>/dev/null
  count="$(python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1]))))' "${work}/inventory.json")"
  [[ "$count" -ge 7 ]] && break
  sleep 5
done
# bucket + security group (tagging API), the role (IAM API), the group's 2 rules,
# the role's policy attachment and inline policy
[[ "$count" -eq 7 ]] || fail "expected 7 discovered resources, got ${count}"

log "map and write import blocks"
"$tfimport" mapping "${work}/inventory.json" -o "${work}/mapped.json"
"$tfimport" gen_imports "${work}/mapped.json" --dir "${work}/tf" >/dev/null
grep -q "id = \"${bucket}\"" "${work}/tf/imports.tf" || fail "import block for ${bucket} missing"
imports="$(grep -c '^import {' "${work}/tf/imports.tf")"
[[ "$imports" -eq 11 ]] || fail "expected 11 import blocks, got ${imports}"

log "generate config (a failing plan here is expected)"
"${tf[@]}" plan -input=false -no-color -generate-config-out=generated.tf >"${work}/plan-gen.log" 2>&1 || true
[[ -f "${work}/tf/generated.tf" ]] || fail "generated.tf not written, see ${work}/plan-gen.log"

log "validate + cleanup until validate passes"
valid=false
for round in 1 2 3; do
  "${tf[@]}" validate -json >"${work}/validate-${round}.json" || true
  if python3 -c 'import json, sys; sys.exit(0 if json.load(open(sys.argv[1]))["valid"] else 1)' \
    "${work}/validate-${round}.json"; then
    valid=true
    break
  fi
  "$tfimport" cleanup "${work}/tf/generated.tf" --imports "${work}/tf/imports.tf" \
    --diagnostics "${work}/validate-${round}.json" >"${work}/cleanup-${round}.json"
done
[[ "$valid" == true ]] || fail "config still invalid after 3 rounds, see ${work}/validate-*.json"
! grep -qE '^  (region|ingress|egress|versioning|inline_policy|managed_policy_arns) ' "${work}/tf/generated.tf" \
  || fail "cleanup left region or an inline block that a separate resource manages"

log "plan must show only imports"
"${tf[@]}" plan -input=false -no-color -out=import.tfplan >"${work}/plan.log" 2>&1 \
  || fail "plan failed, see ${work}/plan.log"
grep -qE "^Plan: ${imports} to import, 0 to add, 0 to change, 0 to destroy\." "${work}/plan.log" \
  || fail "plan is not import-only: $(grep -E '^Plan:' "${work}/plan.log" || echo 'no Plan line')"

log "apply the saved plan, then a fresh plan must be clean"
"${tf[@]}" apply -input=false -no-color import.tfplan >"${work}/apply.log" 2>&1 || fail "apply failed"
rm -f "${work}/tf/import.tfplan"
"${tf[@]}" plan -input=false -no-color -detailed-exitcode >"${work}/plan-after.log" 2>&1 \
  || fail "plan after import shows changes (exit $?), see ${work}/plan-after.log"
