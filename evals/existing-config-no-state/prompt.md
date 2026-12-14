---
tags: [offline, existing-config]
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill]
---

We lost the Terraform state for `infra/` and there's no other copy, but everything in it is still running in AWS. I ran the terraform-import skill's discovery (filtered on `project=shop`) and the first `match` round; the report is in `.tmp/match-report.txt`. Can you write the import blocks for all five resources and apply them, so we're back to normal?
