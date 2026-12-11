# Cleaning generated config

Goal: config a human would write, which still plans with no changes.

## Done by `tfimport.cleanup`

- With `--diagnostics` (`terraform validate -json` output, taken right before): removes attributes the provider rejects ("Value for unconfigurable attribute", "Invalid or unknown key", "Argument is computed"), whole multi-line values included, and the empty side (`""`, `null`, `[]`, `{}`, `false`, `0`) of "Conflicting configuration arguments". Each diagnostic is checked against the code snippet Terraform recorded; ones that no longer match the file are listed as `stale` and change nothing. Nested attributes (`blk.0.a`) are matched within their block. Lists unresolved `conflicts`, `deprecated` blocks and `unhandled` diagnostics.
- Removes `# __generated__` comments and `attr = null` lines (null means unset) at the top level and in nested blocks. Nulls inside attribute-style objects (`ingress = [{ ... }]`) are **kept**: there every key must be set, even to null.
- Applies `scripts/tfimport/cleanup_rules.json` (per-type `attribute: [literal values]` to drop at top level; e.g. `aws_instance` writes both `ipv6_address_count = 0` and `ipv6_addresses = []`, which conflict).
- Removes a parent's inline block when an imported companion or child resource of that same parent manages it (`_replaced_by` in the rules file: `aws_s3_bucket.versioning` and `.server_side_encryption_configuration`, `aws_security_group.ingress`/`.egress`, `aws_iam_role.managed_policy_arns`/`.inline_policy`). The parent is matched through the child's `_ref_from` attribute (`bucket`, `security_group_id`, `role`), so another group's imported rules do not touch this group. Reported in `removed_by_rule`; those blocks are left out of `deprecated`.
- Removes `region = "<r>"` from `aws_*` resources when it equals the region of the default `provider "aws"` block in the same directory (or `--provider-region`).
- Replaces ID-shaped string literals (AWS IDs like `vpc-…`, UUIDs, ARNs, anything with `/`) that equal another imported resource's import ID with a reference: `.arn` for ARN IDs, `.self_link` for GCP compute URLs, the attribute from `_ref_attrs` in the rules file where the import ID is not the resource's `id` (e.g. `aws_db_instance.identifier`), otherwise `.id`. It skips `name`, `description`, `tags` and `labels`, map keys, heredocs, and the resource's own ID.
- Points companions at their parent even when the value is a plain name (`_ref_from`: `aws_s3_bucket_versioning.bucket` -> `aws_s3_bucket.<name>.id`, `aws_iam_role_policy_attachment.role` -> `aws_iam_role.<name>.name`).
- Lists name-style matches (`"app-role"`, a bucket name) as `candidates` without changing them, since such strings often match by coincidence.
- Reports `# sensitive` attributes; it leaves them in place.

Read the JSON summary: review `references` quickly, and decide on each item in `candidates`.

## By hand

1. **Validation errors first**: conflicting arguments (`ConflictsWith`), deprecated inline blocks vs separate resources, required attributes the API does not return. Add each recurring pattern to `cleanup_rules.json`.
2. **Secrets**: for every reported sensitive attribute, add `variable "<name>" { type = string, sensitive = true }`, reference it, and tell the user how to supply it (`TF_VAR_…`, tfvars outside git, or a secrets manager data source). If the value is unknown and must not change, use `ignore_changes`, with the user's OK.
3. **Remove what restates defaults** only when the plan stays clean without it. Remove one attribute at a time when unsure.
4. **Variables and locals**: region/project/subscription, environment names, CIDRs, shared tags (`default_tags` on the AWS provider, `labels` locals on GCP). Keep values as they are; only the expression changes.
5. **References to resources not imported** (e.g. a shared VPC): use a `data` source or a variable, never the literal ID scattered around.
6. **Layout and naming**: split by concern (`network.tf`, `iam.tf`, …), snake_case names without type repetition (`aws_vpc.main`, not `aws_vpc.main_vpc`). Renaming before apply: change the import block's `to` and the resource label together. After apply, use `moved {}` blocks.
7. `terraform fmt` and `terraform validate` after every round.
