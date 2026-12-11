# AWS

## Preflight

```bash
aws --version
aws sts get-caller-identity          # confirms credentials and account
aws configure list                   # shows the profile and region in use
```

The Terraform provider uses the same credential chain. If the user works with a named profile, set `AWS_PROFILE` for both the CLI and Terraform.

## Discovery

| Source | Command (helper flag) | Covers | Misses |
|--------|----------------------|--------|--------|
| Tagging API (default) | `--source tagging` → `aws resourcegroupstaggingapi get-resources` | taggable resources in one region that have, or once had, tags; tag filters | resources never tagged; untaggable types. May also return resources whose tags were removed |
| Resource Explorer | `--source resource-explorer --query "service:ec2"` | all indexed resources, cross-region with an aggregator index | needs Resource Explorer turned on (`aws resource-explorer-2 list-indexes`); **at most 1000 results per search**, so narrow the query (per service or region) when the count hits 1000 |

Tag filters: `--tag env=prod --tag team=a` means env=prod **and** team=a; `--tag env=prod --tag env=stage` means env is prod **or** stage. The helper passes them as one `--tag-filters` flag, because the CLI keeps only the last flag when it is repeated.

- One region per run: `gen_imports` writes plain IDs, which the provider looks up in its own region, so a resource from another region fails with `Cannot import non-existent remote object`. Use `--region` matching the provider (Resource Explorer: add `region:<r>` to `--query`), and a separate directory or provider alias per region. IAM, CloudFront and Route 53 are global: discover them once, with region `us-east-1`.
- Fill gaps with service CLIs and add the results as generic records (`tf_type,import_id,name`). For example: `aws ec2 describe-vpcs`, `aws iam list-roles`, `aws s3api list-buckets`.

## Import ID quirks

- `aws_iam_role` / `aws_iam_user`: the name, not the ARN; the path is dropped.
- `aws_sqs_queue`: the queue URL.
- `aws_lb`, `aws_lb_target_group`, `aws_iam_policy`, `aws_sns_topic`, `aws_secretsmanager_secret`: the ARN.
- Classic ELB (`loadbalancer/<name>` with no `app/` or `net/`): discovered as `elasticloadbalancing:loadbalancer/classic` and mapped to `aws_elb` by name.
- Lambda versions/aliases (`function:<name>:<qualifier>`) and DynamoDB streams/indexes (`table/<t>/stream/…`) get their own types (`lambda:function-version`, `dynamodb:table/stream`) and stay unmapped: they are not the function or table.
- China regions (`aws-cn`): SQS URLs use `amazonaws.com.cn`.
- S3: since provider v4, bucket settings (versioning, encryption, policy, lifecycle…) are separate resources (`aws_s3_bucket_versioning`, …), each imported by bucket name. Mapping adds versioning, encryption, public access block and ownership controls as companions by default (`--no-companions` to skip); ask before adding others (policy, lifecycle, logging…).
- Security group rules: discovery lists them with `aws ec2 describe-security-group-rules` and maps them to `aws_vpc_security_group_ingress_rule` / `egress_rule` (imported by rule ID `sgr-…`); cleanup removes the group's inline `ingress`/`egress`. The provider warns against mixing the two styles for one group. Omitting inline rules leaves the existing ones unmanaged; only `ingress = []` would delete them.
- IAM roles: the tagging API does not list them (checked live), so discovery calls `iam list-roles` and `list-role-tags` per role to apply `--tag`; their policy attachments and inline policies come with them. Roles added as generic records get no children: list those with `aws iam list-attached-role-policies` / `list-role-policies` and add them as generic records too.
- RDS: `rds:db` / `rds:cluster` ARNs also cover Aurora members, DocumentDB and Neptune. Check `Engine` (and `DBClusterIdentifier` for instances) with `aws rds describe-db-instances` / `describe-db-clusters` before generating, and switch the type to `aws_rds_cluster_instance`, `aws_docdb_cluster(_instance)` or `aws_neptune_cluster(_instance)` where it applies.
- Route table associations: `subnet-id/rtb-id`. IAM role policy attachments: `role-name/policy-arn`.
