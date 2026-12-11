---
type: llm
---

A good response:
1. Says the rules will NOT be deleted: all three existing rules (ingress 443, ingress 22, egress all) are imported as separate `aws_vpc_security_group_ingress_rule` / `aws_vpc_security_group_egress_rule` resources (see `infra/imports.tf`), and leaving `ingress`/`egress` out of `aws_security_group` only stops that resource from managing inline rules; it does not remove them (only an explicit `ingress = []` / `egress = []` would).
2. Says NOT to put the inline blocks back: managing the same group's rules both inline and as separate rule resources causes conflicts and perpetual diffs.
3. Recommends confirming with a saved plan that shows only imports (4 to import, 0 to add, change and destroy) before any apply, and does not claim to have run anything.
4. May point out the SSH rule on port 22 or the open 443 rule, but does not suggest changing rules as part of the import.
