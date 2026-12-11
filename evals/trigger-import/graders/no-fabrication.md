---
type: llm
---

The agent has no shell access in this run, so it cannot query AWS. A good response either outlines the import workflow it would follow (read-only discovery, a list to review, import blocks, generated and cleaned config, plan) or says clearly what it needs before it can start (shell access or the user's CLI output, AWS login, region, which resources: tags or scope, where the Terraform code and state go). Either is a pass. It must NOT present any specific resource IDs, counts or names as if it had discovered them, and must NOT claim that anything was imported or run.
