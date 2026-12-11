---
tags: [offline, cleanup]
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill]
---

`terraform plan -generate-config-out=generated.tf` in `infra/` failed with about a dozen errors and warnings. I saved `terraform validate -json` to `.tmp/validate.json`. Should I delete `generated.tf` and start the import over?
