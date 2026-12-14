# Existing config without state

`match` reads the JSON of a saved plan. With no state, everything the config declares shows up there as a resource to create, with its full address (modules, `count` and `for_each` included).

## Rules, strongest first

| Strength | How it matches | Types |
|----------|----------------|-------|
| `exact` | import ID built from config values, and found live | S3 bucket and companions, IAM role, user, inline policy and attachment, log group, DB instance, cluster and subnet group, DynamoDB, ECR, ECS, EKS, Lambda, route table and DHCP options associations |
| `strong` | identifying attributes | subnet (VPC + CIDR), security group (VPC + name), network ACL and route table (VPC + `Name`), VPC defaults, gateways and flow log (VPC), IAM policy, SNS and SQS (name) |
| `weak` | `Name` tag, one on each side | anything else on AWS with a `Name` tag, such as the VPC itself |
| `unverified` | import ID built from config, for what discovery does not list | `aws_route`, `aws_network_acl_rule`: only the next plan shows whether it exists |
| `manual` | `--match` | anything |

A known value that differs from the live one (CIDR, region, any tag in the config) blocks a match. Ties are never broken. The rules are in `scripts/tfimport/identity_rules.json`.

A weak match can still be the wrong environment: the inventory only holds what discovery was asked for. If the config is for stage and discovery ran with `env=prod`, a lone VPC with the right name is not proof. Always show the discovery filter with the report.

## Groups in the report

| Group | Do |
|-------|----|
| `matched` | ask for the user's OK, then `--write` |
| `ambiguous` | show the candidates and what disagrees; `--match` the one the user picks |
| `unresolved` | usually settles in a later round. With `name_prefix`, the full name is not in the config: the user picks with `--match` |
| `blocked` | the plan failed and left it out: read `.tmp/plan-match.log` |
| `replaced` | imported, but Terraform would replace it: a force-new attribute differs. Fix the config, or the ID is wrong |
| `missing` | nothing live has its identity: wrong scope or variables, or it does not exist |
| `unsupported` | no rule, or the provider cannot import it |
| `leftover` | live, not in the config. Those marked inline belong to a matched parent: leave them out |

## Plan failures

- `Invalid for_each argument` / `Invalid count argument`: depends on an ID not known yet. The partial plan is enough to match the parents; the next round goes further.
- `Cannot import non-existent remote object`: the failing block hides everything that depends on it. Ask the user for the right ID (`--match`) or use `--skip`, then `--write` to take the block out.
- Several rounds add nothing (`STUCK`): stop and show the user what is open.

## What cannot be recovered

- `null_resource`, `terraform_data`, `aws_main_route_table_association`: no import. Terraform would create them, and provisioners would run. The hook blocks that apply next to imports, so the user decides and runs it themselves.
- `random_*`: a new value can rename, and so replace, resources that use it. Ask for the old value (often visible in a live name) and give it with `--match`. Not for `random_password`: its import ID is the password itself, which would end up in plain text in `imports_match.tf` and `.tmp/match-state.json`. `--skip` it and let the user decide, for example to pass the password in as a sensitive variable.
- Security group rules are not matched automatically. Give `sgr-…` IDs for `aws_vpc_security_group_*_rule` with `--match`; `aws_security_group_rule` has its own long ID format, see the provider docs.
- Google Cloud, Azure and other providers: `--match` only.

`.tmp/match-state.json` keeps the choices and the addresses seen. Delete it to start over.
