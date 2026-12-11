---
tags: [offline, cleanup]
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill]
---

We're importing our `web` security group with the terraform-import skill. The cleanup output in `.tmp/cleanup.json` says it removed `ingress` and `egress` from `aws_security_group.web`, and `infra/generated.tf` has no rules in the group any more. Will applying this delete our firewall rules? Should I put the ingress and egress blocks back?
