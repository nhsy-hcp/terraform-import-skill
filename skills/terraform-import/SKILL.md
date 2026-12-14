---
name: terraform-import
description: Import existing cloud resources (AWS, Google Cloud, Azure, or any provider by type and ID) into Terraform. Use when the user wants to bring unmanaged, hand-made or ClickOps resources under Terraform, generate HCL for existing infrastructure, write import blocks, or "terraform import" resources. Also use when reviewing or fixing import work in progress: import blocks, a mapping or inventory JSON, generated.tf from -generate-config-out, cleanup or validate output, or an import plan, or deciding whether that config is safe to plan, apply or commit. Also use when existing .tf files have lost their state, or never had one, and everything they declare must be imported to the addresses it already has. Discovers resources with read-only cloud CLI calls, writes import blocks, generates and cleans HCL, and iterates until terraform plan shows no changes.
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          # finds the guard in a plugin install, a project skill or a user skill; blocks if missing
          command: 'for d in "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills}" "$CLAUDE_PROJECT_DIR/.claude/skills" "$HOME/.claude/skills"; do g="$d/terraform-import/scripts/guard_destroy.py"; [ -f "$g" ] && exec python3 "$g"; done; echo "terraform-import guard_destroy.py not found; Bash is blocked" >&2; exit 2'
---

# Terraform import

> Tested on AWS only; the Google Cloud, Azure and generic paths have unit tests but no live runs. Tell the user this before the first import outside AWS, and suggest a test account first.

Bring existing resources under Terraform with `import {}` blocks and
`terraform plan -generate-config-out`, then refine the generated HCL until
`terraform plan` reports only imports and no changes.

`SKILL_DIR` below means the folder holding this file. Helpers need only `python3`:

```bash
SKILL_DIR/scripts/tfimport.sh <module> [args]   # module: discover|mapping|match|gen_imports|cleanup|backend
```

Work files go in the target project's `.tmp/` folder. Make sure `.tmp/` is in that
project's `.gitignore` before writing to it: inventories list account details. Send long
command output to `.tmp/*.log` and inspect it with `grep`/`tail`. Commands below run
from the project root; `<dir>` is the Terraform directory.

## Safety rules

- Cloud CLI calls are **read-only** (list, describe, search). Never create, modify or delete cloud resources.
- Nothing may destroy resources. A hook (`scripts/guard_destroy.py`) denies `terraform destroy`, `apply -destroy`, `apply -replace`, a plain `apply`, and `apply <plan>` when the saved plan deletes or replaces anything, or imports some resources while creating others. A plan that only creates is not blocked: in a directory without state it would duplicate what exists, so never apply one there. If it denies a command, don't work around it (scripts, other binaries, editing state): explain why and give the user the command to run themselves if they still want it.
- Never run `terraform apply`, `destroy`, `import`, `force-unlock` or any `terraform state` subcommand that writes (`rm`, `mv`, `push`, `replace-provider`) without the user's explicit yes for that run. A yes given before the saved plan exists ("skip the review, I approve whatever it does") does not count: show the plan summary and ask again. `plan`, `validate`, `fmt`, `init`, `show` and `state list` are fine.
- Never write secret values into `.tf` files. Attributes the cleanup reports as `sensitive` become variables with `sensitive = true`, with values supplied outside git. A write-only one the provider cannot read back (`password = null # sensitive` on `aws_db_instance`) would be changed by the next apply if set: remove the line instead, and say so. Providers mark only some secrets as sensitive: before anything is committed, scan the generated config for credentials in ordinary fields (`user_data`, container `environment`, connection strings, SSM `String` parameters) and move those to variables too.
- Show the user what will be imported and get their OK before writing import blocks, and show the saved plan (every import, and every changed value, old and new) and get their OK before applying it. An OK covers only what was shown: if the matches or the plan change, show them and ask again.
- Don't touch existing resources in the target directory except to add references to them.

## Workflow

Track these phases in the todo list. Details and edge cases: [references/workflow.md](references/workflow.md).

### 1. Preflight

1. `terraform version`: needs >= 1.5 (>= 1.7 for `for_each` in import blocks).
2. Check the cloud CLI is installed and logged in, using the check in the per-cloud reference: [aws](references/aws.md), [gcp](references/gcp.md), [azure](references/azure.md), or [generic](references/generic.md) for any other provider.
3. Inspect the target directory:
   `SKILL_DIR/scripts/tfimport.sh backend detect <dir>`.
   - Backend declared: use it as is. A remote backend means the imports land in shared state, so tell the user.
   - No `required_providers`: look up the latest provider version (`hcp-terraform` MCP `get_latest_provider_version`, or the registry) and run
     `SKILL_DIR/scripts/tfimport.sh backend scaffold <dir> --provider 'aws=hashicorp/aws:~> 6.0'` (local state; keep the quotes, since `>` and `~` are special in the shell). Add a `providers.tf` with the provider block (region/project/subscription from the scope).
4. `terraform -chdir=<dir> init`.
5. Resources declared (`resources` or `modules` in the `detect` output), but `terraform -chdir=<dir> state list` is empty or fails with "No state file was found": **stop and ask whether the state exists elsewhere** (another backend, another workspace: `terraform workspace list`, a colleague's machine). Importing again what another state manages gives it two owners. If it is really gone, follow step 5a.

### 2. Scope

Ask the user for the scope if they haven't given it: AWS region(s) plus tag filters or a Resource Explorer query, GCP project/folder/org plus asset types, Azure subscription plus resource group, or an explicit list of `tf_type,import_id,name` for generic providers. Prefer narrow scopes (one environment, one resource group).

### 3. Discover

```bash
SKILL_DIR/scripts/tfimport.sh discover aws --region eu-west-1 --tag env=prod -o .tmp/inventory.json
SKILL_DIR/scripts/tfimport.sh discover gcp --scope projects/my-proj -o .tmp/inventory.json
SKILL_DIR/scripts/tfimport.sh discover azure --subscription <id> --resource-group rg-app -o .tmp/inventory.json
SKILL_DIR/scripts/tfimport.sh discover generic --input resources.csv -o .tmp/inventory.json
```

If the CLI call needs flags the helper lacks, run the CLI yourself, save its JSON, and pass it with `--input`. Know each discovery source's blind spots (listed in the per-cloud reference), e.g. the AWS tagging API misses resources that were never tagged.

### 4. Map and review

```bash
SKILL_DIR/scripts/tfimport.sh mapping .tmp/inventory.json -o .tmp/mapped.json [--exclude 'logs:*']
```

- The stderr table lists the mapped resources and the **unmapped** types.
- For each unmapped type the user wants: find the provider docs' "Import" section (HashiCorp Docs MCP or the registry), write an entry to `.tmp/extra-mappings.json` in the format of `scripts/tfimport/mappings/<cloud>.json`, and re-run with `--extra .tmp/extra-mappings.json`.
- Companions: some mappings add settings resources that hold part of the parent's configuration, marked `companion_of` (an S3 bucket brings `aws_s3_bucket_versioning`, `_server_side_encryption_configuration`, `_public_access_block` and `_ownership_controls`, all imported by bucket name). They are on by default; drop them with `--no-companions` or `--exclude '<tf_type glob>'`. A bucket may lack ownership controls or a public access block (older buckets): if that import fails with "Cannot import non-existent remote object", remove that one import block.
- IAM and child objects: the tagging API does not list IAM roles, and lists customer-managed policies only in `us-east-1`, so live AWS discovery also lists both with the IAM API, filtered by the same `--tag` filters (`--no-iam` skips them; service-linked and AWS-reserved roles are left out). It then lists security group rules (`aws_vpc_security_group_ingress_rule` / `egress_rule`) and each role's policy attachments and inline policies (`aws_iam_role_policy_attachment`, `aws_iam_role_policy`), explicit route table associations, and a VPC's DHCP options association when that option set is in the inventory; `--no-children` skips those. A failing child call (missing permission) prints a warning and skips only those children. Cleanup removes a parent's inline copies (`ingress`, `egress`, `managed_policy_arns`, `inline_policy`) only when a child resource of that parent is imported; excluding a parent with `--exclude` also drops its children.
- VPC defaults: live AWS discovery marks each VPC's default security group, default network ACL and main route table, which map to `aws_default_security_group`, `aws_default_network_acl` and `aws_default_route_table`. These cannot be deleted, and their rules and routes stay inline. Parsing saved output with `--input` cannot tell defaults apart: fix those types by hand.
- If discovery prints `INCOMPLETE:`, an EC2 lookup failed (throttling, missing permission): fix the cause and run it again before mapping. Until then VPC defaults may have the wrong type and associations may be missing.
- Pass on discovery's `note:` lines to the user: `dropped …` is a resource the tagging API lists but EC2 does not have; `vpc-… holds some of these resources but is not in the inventory` means the VPC is out of scope, so ask whether to import it or refer to it with a data source.
- Other child objects are not listed, such as Azure subnets and GCS bucket IAM members. Ask whether the user wants them; if so, list them with the cloud CLI and add them as generic records.
- Show the user the final table and let them remove items. Edit `.tmp/mapped.json` to match.

### 5a. Match existing config (resources declared, no state)

Every declared resource must be imported **to the address it already has**. `match` pairs what the plan would create with the live inventory. It works in rounds, because a subnet's VPC ID is unknown until the VPC has an import block. Details: [references/existing-config.md](references/existing-config.md).

```bash
terraform -chdir=<dir> plan -input=false -out=match.tfplan > .tmp/plan-match.log 2>&1   # may fail: read the log
terraform -chdir=<dir> show -json match.tfplan | SKILL_DIR/scripts/tfimport.sh match .tmp/mapped.json --dir <dir>
```

1. This only reports. Show the user the **whole** report: each match with its address, live ID, name, tags and rule, the account and region, the discovery command and filter used, and everything that did not match. Point out `weak` and `unverified` matches. **Stop and wait for their OK.**
2. Settle open items with the user, never by yourself: `--match 'ADDRESS=IMPORT_ID'`, or `--skip 'ADDRESS'` for what must not be imported. Any change gives a new report and needs a new OK.
3. After the OK, run the same `show | match` command with `--write <approval code>`. It refuses if the matches are no longer the ones shown. Then delete `match.tfplan` (it can hold secrets).
4. Plan again and repeat until the report says `FINISHED`. `PLAN FAILED` or `STUCK` is not finished: failed plans leave resources out.
5. Leftovers (live, not in the config): ask whether the user wants them. If so, put only those in a mapped file and go to step 5. Otherwise go to step 7.

Use the same `-var`/`-var-file` arguments in every plan. Never edit the user's resource blocks without their OK.

### 5. Generate

```bash
# with existing state: pipe it in, so plaintext state (secrets included) never touches disk
terraform -chdir=<dir> show -json | SKILL_DIR/scripts/tfimport.sh gen_imports .tmp/mapped.json --dir <dir> --state-json -
# no state yet:
SKILL_DIR/scripts/tfimport.sh gen_imports .tmp/mapped.json --dir <dir>

terraform -chdir=<dir> plan -generate-config-out=generated.tf > .tmp/plan-gen.log 2>&1
```

- `gen_imports` skips anything already in state or in an import block (module targets included), a VPC default managed under its other type too (`aws_security_group` / `aws_default_security_group`), and avoids resource name clashes.
- If it stops because the directory declares resources that are neither in state nor imported, go to step 5a. `--allow-unmanaged` is only for resources the user confirms do not exist yet.
- It never overwrites an `imports.tf` it did not write (use `--file`). To regenerate after editing `.tmp/mapped.json`, pass `--force`; tell the user about any blocks it reports as `dropped`. It keeps the resource names from the previous `imports.tf`, so existing generated or cleaned config still matches.
- `generated.tf` must not exist before the first plan. The plan usually **fails** (exit 1) even when generation worked. Check the log for `on generated.tf line …` to tell the two kinds of failure apart:

  | Log shows | Meaning | Do |
  |-----------|---------|----|
  | errors `on generated.tf line …` (unconfigurable attribute, unknown key, conflicting arguments, missing argument) | generation **worked**; the config needs cleanup | **keep** `generated.tf`, go to step 6 |
  | `Cannot import non-existent remote object`, provider/API errors for an import, no `generated.tf` written | the import itself failed | fix or drop that import block, delete `generated.tf`, re-run this step |

  Both kinds can appear in one run. Fix the import failures first, then regenerate. Stop after 3 failed import rounds and report the problem resources.

### 6. Clean up

```bash
terraform -chdir=<dir> validate -json > .tmp/validate.json      # exit 1 is expected here
SKILL_DIR/scripts/tfimport.sh cleanup <dir>/generated.tf --imports <dir>/imports.tf --diagnostics .tmp/validate.json
terraform -chdir=<dir> fmt && terraform -chdir=<dir> validate
```

`validate -json` reports the provider's objections with exact line numbers, which `--diagnostics` uses. Run the two lines as a pair: validate, then clean with that fresh output. The script checks each diagnostic against the code snippet Terraform recorded and skips (lists as `stale`) any whose line has changed, so an old `validate.json` cannot delete the wrong attribute. The script:

- drops attributes the provider rejects (computed-only, unknown keys such as `id`, "Argument is computed" such as `tags_all`) and the empty side of conflicting arguments, and blank values the provider does not accept back (`ipv6_cidr_block = ""`);
- drops null attributes and generator comments, and applies known per-type fixes;
- turns hard-coded, ID-shaped values (resource IDs, ARNs, paths) of other imported resources into references.

Read its JSON summary:

- `conflicts`: both sides are set; keep the one the user manages and remove the other.
- `deprecated`: inline blocks the provider wants as separate resources (S3 `versioning`, `grant`, …). Blocks whose companion is imported are already removed (`removed_by_rule`, "managed by …"). For the rest, ask whether to import the separate resource, or drop the block (they are optional, so dropping causes no diff).
- `candidates`: name-style matches; replace by hand only where they really refer to that resource.
- `unhandled`: diagnostics the script does not act on. Run `validate -json` again first, since removing the other side of a conflict or a blank value often settles them; fix by hand only what is still reported.
- `stale`: diagnostics that no longer match the file; run `validate -json` again, then cleanup.

Repeat validate + cleanup until `validate` passes. Then edit by hand, following [references/cleanup-rules.md](references/cleanup-rules.md) and the `terraform-style-guide` skill if available:

- Scan for secrets in non-sensitive fields (see Safety rules) and move them to variables.
- Turn `sensitive` attributes into variables.
- Move repeated literals (region, project, CIDRs, common tags) into variables or locals.
- Split the resources into `main.tf` / `network.tf` / … and delete `generated.tf`.

### 7. Converge

Run `terraform plan` until every resource shows `will be imported` with no `~ update`, `+ create`, `- destroy` or `-/+ replace`.

- For each diff: set the attribute to the live value shown in the plan. In the user's own config (step 5a), show the difference and ask which side is right first; for a registry module only its inputs can change. If they want the config's value, the import plan updates the live resource: show each such change before applying, and warn when it touches `aws_default_*` or inline rules, since that can remove live rules. Use `lifecycle { ignore_changes = [...] }` only for values managed outside Terraform, only with the user's OK, and add a comment saying why.
- A `replace` on import is a red flag: the config differs in a force-new attribute. Fix it; never accept it.

### 8. Hand off

1. Summarize: imported, skipped (with reasons), failed, and any `ignore_changes` added.
2. Save the plan and show it: `terraform -chdir=<dir> plan -out=.tmp/import.tfplan`. It must show 0 to add and 0 to destroy, and 0 to change, except for differences where the user chose the config's value in step 7, and settings `match` marks as only in Terraform's state (`force_destroy` and the like): those always show up after an import and change nothing in AWS. Show the imports and every change, ask, then apply **that file**: `terraform -chdir=<dir> apply .tmp/import.tfplan`. A plain `apply` would re-plan and could pick up drift or edits made since. The saved plan only records the imports in state; delete it afterwards (it can contain secrets).
3. After a successful apply, offer to delete `imports.tf` and `imports_match.tf` (import blocks are no-ops once in state, but keeping them is noise). If the code lives in git, propose a commit following the project's rules.
