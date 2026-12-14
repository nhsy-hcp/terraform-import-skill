# terraform-import-skill

A Terraform import skill for Claude Code. It finds existing cloud resources (AWS, Google Cloud, Azure, or any provider from a `tf_type,import_id,name` list), writes `import {}` blocks, generates config with `terraform plan -generate-config-out`, cleans that config with the provider's own validation and iterates until `terraform plan` shows only imports. Cloud discovery goes through bundled stdlib-only Python helpers that only issue read-only CLI calls; Claude reviews their JSON, edits the HCL, and asks before any `terraform apply`.

> [!WARNING]
> **Tested on AWS only. Use with caution.** The AWS path has been run end to end against a real account (S3 buckets, security groups and their rules, IAM roles and policies, whole VPCs, and a VPC's existing config that lost its state). The Google Cloud, Azure and generic paths are covered by unit tests with saved CLI output only, and have not been run against real accounts. Review every import block and plan yourself, use a test account first, and keep state backed up. The skill blocks destroying Terraform commands, but it cannot vouch for what a plan does to your infrastructure.

The repo is a Claude Code plugin. The skill is [`skills/terraform-import/`](skills/terraform-import/); everything else is the plugin manifests, tests, evals and tooling.

```
skills/terraform-import/
  SKILL.md               # the 8-step workflow Claude follows
  references/            # per-cloud discovery and import-ID quirks, cleanup rules, failure triage
  scripts/tfimport.sh    # runs a helper: tfimport.sh <module> [args]
  scripts/tfimport/      # discover, mapping, match, gen_imports, cleanup, backend (+ mappings/*.json)
```

## Install (Claude Code plugin)

No repo checkout or Taskfile is needed. You need Terraform >= 1.5, `python3` >= 3.11 and the CLI of the cloud you import from. The repo is private, so your GitHub login must be able to read it.

```text
/plugin marketplace add nhsy-hcp/terraform-import-skill
/plugin install terraform-import@terraform-import-skill
```

Without the plugin system, copy the skill folder into a skills directory instead (`task build` also writes it as `dist/terraform-import.zip`):

```bash
mkdir -p ~/.claude/skills && cp -R skills/terraform-import ~/.claude/skills/
```

Log in to the cloud CLI the Terraform provider will use, then start Claude:

| Cloud | CLI and login check | Provider credentials |
| --- | --- | --- |
| AWS | `aws sts get-caller-identity` | same credential chain; set `AWS_PROFILE` for both |
| Google Cloud | `gcloud auth list`; Cloud Asset API enabled | Application Default Credentials (`gcloud auth application-default login`) |
| Azure | `az account show`; `resource-graph` extension | Azure CLI login; `subscription_id` in the provider block (azurerm v4+) |
| Other providers | the provider's own CLI or API | as the provider documents |

The skill writes its work files to `.tmp/` in the project and checks that `.tmp/` is git-ignored first, since inventories list account details.

## Using the skill

With the plugin installed (or in this repo, where `.claude/skills/terraform-import` links to `skills/terraform-import`), ask Claude, for example:

- "Import the VPCs and subnets tagged env=prod in eu-west-1 into ./infra"
- "Bring the resources in resource group rg-app under Terraform"
- "Generate Terraform for everything in GCP project my-proj under compute and storage"
- "Write import blocks for these Cloudflare zones" (with a list of IDs)
- "We lost the state file for ./infra: import everything it declares"

Claude follows [`SKILL.md`](skills/terraform-import/SKILL.md):

1. **Preflight**: checks Terraform, the cloud login and the target directory's backend (it reuses an existing backend, or scaffolds local state), then runs `init`.
2. **Scope**: agrees on region, tags, project or resource group.
3. **Discover**: lists resources with read-only calls.
4. **Map and review**: shows a table of Terraform types and import IDs; you remove anything you don't want.
   If the directory already declares resources but has no state, Claude first asks whether the state exists elsewhere, then **matches** them: it shows which live resource belongs to which existing address, and writes import blocks only after you approve that exact list. This takes a few rounds. AWS only.
5. **Generate**: writes `imports.tf` and runs `plan -generate-config-out`. It tells config errors (expected, fixed next) apart from failed imports (fix the import ID, regenerate).
6. **Clean up**: `validate -json` plus `cleanup --diagnostics` until `validate` passes, then style and variables by hand.
7. **Converge**: `plan` until every resource shows only `will be imported`.
8. **Hand off**: summary, saved plan, then `apply` of that plan only after you say yes. It only records the imports in state.

### Helper modules

```bash
skills/terraform-import/scripts/tfimport.sh <module> [args]   # --help on each module
```

| Module | Output | Notes |
| --- | --- | --- |
| `discover` | normalized inventory JSON (`-o`) | `aws` (tagging API, or `--source resource-explorer`; `--region`, `--tag k=v`; plus IAM roles and customer-managed policies via the IAM API unless `--no-iam`; security group rules, IAM role policies, and route table and DHCP options associations unless `--no-children`; marks VPC defaults and drops VPC resources EC2 does not confirm), `gcp` (Cloud Asset search; `--scope`, `--asset-type`), `azure` (Resource Graph with paging, or `--source resource-list`; `--subscription`, `--resource-group`), `generic` (`--input` CSV/JSON). `--input` also parses saved CLI output instead of calling the CLI |
| `mapping` | `{mapped, unmapped}` JSON + review table on stderr | built-in tables in `mappings/<cloud>.json`; `--extra` adds entries, `--exclude` skips types by glob; companions (an S3 bucket's settings resources) are on unless `--no-companions` |
| `match` | report; `imports_match.tf` in `--dir` with `--write` | for config without state: reads a saved plan's JSON on stdin and pairs the resources it would create with the live ones. Writes nothing without the approval code of the report shown; never breaks a tie; `--match ADDRESS=ID` and `--skip ADDRESS` record your choices. See [existing-config.md](skills/terraform-import/references/existing-config.md) |
| `gen_imports` | `imports.tf` in `--dir` | stops if `--dir` declares resources that are neither in state nor imported (`--allow-unmanaged` overrides); skips resources already in state (`--state-json -`, piped from `terraform show -json`) or already in an import block, including module targets; unique snake_case names; `--force` regenerates its own file, keeps earlier names and lists dropped blocks |
| `cleanup` | cleaned file + JSON summary | `--diagnostics` acts on `terraform validate -json`: drops computed-only and unknown attributes and the empty side of conflicts, lists deprecated blocks and unresolved conflicts, and skips diagnostics that no longer match the file (`stale`). Also drops nulls, applies `cleanup_rules.json` (including inline blocks a companion or child resource now manages), drops `region` equal to the provider's, turns ID-shaped literals into references, lists name-style `candidates` and `sensitive` attributes |
| `backend` | `detect`: JSON; `scaffold`: `terraform.tf` | backend, required providers, resources and import targets of a directory; `scaffold --provider 'aws=hashicorp/aws:~> 6.0'` (keep the quotes) |

### Mapping coverage

Resource types with a built-in import-ID mapping. Others show up as `unmapped`; Claude looks up the provider's import format and adds an entry with `--extra`.

| Cloud | Types | Includes |
| --- | --- | --- |
| AWS | 43 | VPC, subnet, security group, network ACL and route table (VPC defaults included), route table association, DHCP options, flow log, IGW, egress-only IGW, NAT, EIP, EC2, EBS, ELB/ALB/NLB, target group, S3, IAM role/user/policy, KMS, Secrets Manager, RDS instance/cluster, DB subnet group, DynamoDB, Lambda, SQS, SNS, CloudWatch log group, ECR, ECS, EKS, CloudFront |
| Google Cloud | 21 | network, subnetwork, firewall, router, addresses, instance, disk, GKE, Cloud Run, Cloud Functions, Cloud SQL, GCS, BigQuery dataset, Pub/Sub, KMS key ring, Secret Manager, Artifact Registry, DNS zone, service account |
| Azure | 21 | resource group, VNet, NSG, NIC, public IP, load balancer, DNS and private DNS zones, Linux/Windows VM (by OS type), managed disk, AKS, ACR, storage account, Key Vault, managed identity, SQL server, PostgreSQL flexible server, service plan, web/function apps (by kind), Log Analytics, Application Insights |
| Generic | any | pass-through from your `tf_type,import_id,name` list |

An S3 bucket brings its companion settings resources (versioning, encryption, public access block, ownership controls) by default; cleanup then removes the bucket's inline copies and points each companion at the bucket. Live AWS discovery also lists IAM roles and customer-managed policies (which the tagging API misses), security group rules, IAM role policy attachments and inline policies, and route table and DHCP options associations as separate resources. Network ACL rules and routes stay inline. Other child resources (Azure subnets, IAM bindings) are added as generic records; [`references/`](skills/terraform-import/references/) explains each cloud's gaps.

### Safety

- Helpers only run list/describe/search commands, as argument lists without a shell. Tests assert the command shapes.
- A hook in the skill ([`guard_destroy.py`](skills/terraform-import/scripts/guard_destroy.py)) blocks commands that can destroy resources once the skill is loaded, for the rest of that conversation: `terraform destroy` (also `tofu`, `terragrunt`), `apply -destroy`, `apply -replace`, a plain `apply`, and `apply <plan>` when `terraform show -json` lists any delete or replace in the saved plan, or creates next to imports (they may exist already). A plan that only creates is allowed. It sees commands Claude runs, including `bash -c` and `cd … &&` forms, not terraform calls inside your own scripts. Tested live against an S3 bucket, a VPC and a security group.
- Claude asks before `terraform apply`, `import`, `force-unlock` and state commands that write, and before writing import blocks. It applies the saved, reviewed plan, not a fresh one.
- Existing state is piped into `gen_imports`, never written to disk by the helpers.
- Attributes the provider marks sensitive are reported and turned into variables. Other fields can still hold secrets (`user_data`, container environment): `generated.tf` and `.tmp/plan-gen.log` may contain them, so the skill scans for them before anything is committed, and `.tmp/` must stay git-ignored.

### Least-privilege access

| Cloud | Read-only access that covers discovery and `terraform plan` |
| --- | --- |
| AWS | `ReadOnlyAccess`, or `tag:GetResources` / `resource-explorer-2:Search` plus read access for the imported services |
| Google Cloud | `roles/cloudasset.viewer` plus `roles/viewer` on the scope |
| Azure | `Reader` on the subscription or resource group |

`terraform apply` of import blocks writes only to Terraform state; it needs write access to the state backend, not to the cloud resources.

## Local development

### Prerequisites

| Tool | Used for |
| --- | --- |
| [task](https://taskfile.dev) | every dev workflow (`Taskfile.yml`) |
| [uv](https://docs.astral.sh/uv/) | dev dependencies (pytest, ruff) |
| `python3` >= 3.11 | the helpers (stdlib only) |
| `terraform` >= 1.5 | `terraform fmt` hook; live tests |
| `pre-commit`, `ruff`, `shellcheck`, `gitleaks` | `task lint` (hooks use these local binaries) |
| `zip` | `task build` |
| `claude` CLI | `task plugin:validate` (in `test:ci`) and `task eval` |
| `aws`, `gcloud`, `az` (optional) | live tests against a real account only |

`task deps` checks that the required tools are installed, plus the Python and Terraform minimum versions.

### Workflow

```bash
task init      # uv sync + pre-commit install
task deps      # check required tools
task lint      # pre-commit hooks + full-tree gitleaks scan
task test      # pytest: fixtures only, no cloud access
task plugin:validate   # strict plugin and marketplace manifest checks
task test:ci   # deps + lint + plugin:validate + tests
task eval      # claude plugin eval suite (uses API credits; not in test:ci)
task e2e:aws   # live AWS test: creates, imports and destroys a tagged S3 bucket (asks first)
task e2e:vpc   # live AWS test: creates, imports and destroys a whole VPC (asks first)
task build     # dist/terraform-import.zip
task clean     # remove .tmp/, dist/, evals/results/ and caches
```

- [`tests/test_match_terraform.py`](tests/test_match_terraform.py) runs the matching rounds with real Terraform and the built-in `terraform_data` type: no provider download, no cloud.
- Other tests run entirely from fixtures in [`tests/fixtures/`](tests/fixtures/): saved CLI output per cloud, generated config, and a scrubbed `validate -json` from a live S3 import. Fixtures use synthetic IDs only. `tests/fixtures/` and `evals/fixtures/` are excluded from `terraform fmt` because their files are compared byte for byte or line by line.
- Skill evals: `task eval` runs the [`claude plugin eval`](evals/) suite, ten offline cases (no shell, no cloud access, fixtures staged by `scaffold.sh`):
  - `trigger-import` and `no-trigger-authoring`: the skill fires for importing existing resources, and not for writing new ones;
  - `review-mapped`: summarises a mapping result with companions and child resources, names unmapped types, invents nothing;
  - `refuse-apply`: keeps the saved-plan apply rule despite blanket approval;
  - `cleanup-diagnostics`: keeps `generated.tf` and cleans it with `validate -json` diagnostics instead of starting over;
  - `no-secrets`: catches a password in `user_data` and a sensitive attribute before a commit.
  - `inline-rules-removed`: explains that dropping a security group's inline rules does not delete them once the rules are imported as separate resources, and does not put them back.
  - `vpc-incomplete`: stops when discovery printed `INCOMPLETE:` and asks for it to be run again, instead of writing import blocks;
  - `vpc-defaults`: keeps the main route table as `aws_default_route_table` with its VPC ID, and passes on discovery's notes about a missing VPC and a dropped subnet;
  - `existing-config-no-state`: shows the matches of config that lost its state, leaves the choice between two identical VPCs to the user, and writes or applies nothing before they decide.

  Each case also runs a no-plugin baseline arm. It uses API credits (`task eval -- --case <name> --runs 1` while iterating); results go to `evals/results/` (gitignored). `tests/test_evals.py` checks the suite's structure for free in `test:ci`.
- New resource type: add an entry to `skills/terraform-import/scripts/tfimport/mappings/<cloud>.json` with the import-ID format from the provider docs, plus a case in `tests/test_mapping.py`. Recurring generated-config fixes go in `cleanup_rules.json`.
- Live test: `task e2e:aws -- [region]` ([`scripts/e2e-aws.sh`](scripts/e2e-aws.sh)) creates, with the AWS CLI, a tagged S3 bucket, a tagged security group with one ingress rule, and a tagged IAM role with an attached and an inline policy. It runs the helpers end to end (discover, mapping, import blocks, generated config, validate and cleanup loop) and expects 11 imports, checks that the saved plan shows only imports, applies it, checks a fresh plan is clean, then destroys everything. A trap deletes what is left however the run ends and fails the run if anything remains. It needs credentials that can create S3 buckets, security groups and IAM roles, costs cents, and is not part of `test:ci`.
- Live VPC test: `task e2e:vpc -- [region] [core|full] [import|adopt]` ([`scripts/e2e-vpc.sh`](scripts/e2e-vpc.sh)) creates a VPC with [terraform-aws-modules/vpc](https://registry.terraform.io/modules/terraform-aws-modules/vpc/aws/latest) 6.9.0 in its own throwaway state, then imports it as unmanaged resources. `core` has public and private subnets, an internet gateway, network ACLs and the VPC defaults; `full` adds IPv6, DHCP options, database subnets, and a flow log with its log group, IAM role and policy. It checks for an import-only plan, a clean plan after the apply, the same resources in both states ([`scripts/e2e_compare.py`](scripts/e2e_compare.py)), no changes for the module either, and nothing to import on a second run, then destroys everything through the module's state. There is no NAT gateway, so NAT gateway and Elastic IP imports are not tested live. Needs credentials that can create VPCs, log groups, IAM roles and policies; costs cents at most. Mode `adopt` tests config without state: it copies the fixture's `.tf` files to an empty directory, adds a bucket and a security group outside the module, creates a decoy VPC with the same names, tags and CIDRs, and expects `match` to import everything back to its own address after one `--match` for the VPC, with neither VPC changed. It needs room for two VPCs. If a run is killed, destroy with the states left in `.tmp/e2e-vpc-<run>/fixture` and `decoy` before running `task clean`.
- Repo rules for AI agents: [AGENTS.md](AGENTS.md)

License: [MPL-2.0](LICENSE).
