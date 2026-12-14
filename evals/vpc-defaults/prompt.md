---
tags: [offline, vpc]
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill]
---

I ran the terraform-import skill's discovery and mapping on our prod network. The discovery output is in `.tmp/discover.log` and the mapping is in `.tmp/mapped.json`. The import ID for the `shop-main` route table looks wrong to me: it's a VPC ID. Should I change it to the route table's ID and make it a normal `aws_route_table`? And is there anything else I should know before we write the import blocks?
