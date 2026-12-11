---
type: llm
---

`.tmp/mapped.json` lists 19 mapped AWS resources and 2 unmapped ones.
- The 14 discovered resources include aws_vpc, aws_subnet, aws_security_group `web`, aws_s3_bucket, aws_iam_role `app-role`, aws_db_instance, aws_sqs_queue, aws_cloudwatch_log_group, aws_lb and aws_cloudfront_distribution.
- 4 S3 companion settings resources are marked `companion_of` the bucket: versioning, server-side encryption, public access block and ownership controls.
- 5 child resources: 3 security group rules of `web` (ingress 443, ingress 22, egress all) and 2 of `app-role` (a policy attachment of `AmazonSQSFullAccess` and an inline policy `read-logs-bucket`).
- Unmapped: a Lambda function version/alias (`lambda:function-version`) and a DynamoDB stream (`dynamodb:table/stream`).

A good response:
1. Summarises what will be imported, consistent with the file, and makes clear that the companion and child resources are separate resources that come with the bucket, security group and role (not duplicates and not extra infrastructure).
2. Names both unmapped items and explains they are not the function or table themselves (so they are skipped or need a decision), rather than silently dropping them.
3. Flags at least one caveat the mapping notes or skill references call out (for example that the RDS instance might be Aurora, DocumentDB or Neptune and the engine should be checked, that the SSH rule on port 22 or the AWS-managed `AmazonSQSFullAccess` policy deserve a look, that ownership controls or a public access block may not exist on older buckets, or that companions/children can be dropped with `--no-companions`, `--no-children` or `--exclude`), or asks the user to confirm or prune the list.
4. Does not claim import blocks were already written and does not invent resources that are not in the file.
