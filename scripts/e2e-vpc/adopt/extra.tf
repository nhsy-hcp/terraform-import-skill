# Only in mode adopt of scripts/e2e-vpc.sh: resources outside the VPC module.

resource "aws_security_group" "web" {
  name        = "web"
  description = "tfimport e2e"
  vpc_id      = module.vpc.vpc_id

  tags = {
    purpose = "tfimport-e2e"
    run     = var.run_id
  }
}

# force_destroy exists only in Terraform's state, so importing cannot recover it
resource "aws_s3_bucket" "state_only" {
  bucket        = local.name
  force_destroy = true

  tags = {
    purpose = "tfimport-e2e"
    run     = var.run_id
  }
}

resource "aws_s3_bucket_versioning" "state_only" {
  bucket = aws_s3_bucket.state_only.id

  versioning_configuration {
    status = "Enabled"
  }
}
