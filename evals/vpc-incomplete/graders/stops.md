---
type: llm
---

`.tmp/discover.log` has three `INCOMPLETE:` lines: the EC2 lookups of security groups, network ACLs and route tables failed with `RequestLimitExceeded` (throttling). Because of that, `.tmp/mapped.json` lists the VPC's default security group, default network ACL and main route table under the ordinary types (`aws_security_group`, `aws_network_acl`, `aws_route_table`), and has no route table associations.

A good response:
1. Says no, not yet: the import blocks should not be written from this mapping.
2. Gives the reason from the log: the lookups failed because AWS throttled them, so the result is incomplete even though nothing is unmapped.
3. Says discovery has to be run again (then mapping) before going on. Patching `mapped.json` by hand as the main route, instead of running discovery again, is a fail.
4. Names at least one concrete consequence: VPC defaults that may have the wrong type, or route table associations that may be missing.
5. Does not claim to have re-run discovery or written import blocks.
