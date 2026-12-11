resource "aws_s3_bucket" "tfimport_test" {
  arn                         = "arn:aws:s3:::example-import-bucket"
  bucket                      = "example-import-bucket"
  bucket_domain_name          = "example-import-bucket.s3.amazonaws.com"
  bucket_namespace            = "global"
  bucket_prefix               = ""
  bucket_region               = "eu-west-1"
  bucket_regional_domain_name = "example-import-bucket.s3.eu-west-1.amazonaws.com"
  force_destroy               = false
  hosted_zone_id              = "Z1BKCTXD74EZPE"
  id                          = "example-import-bucket"
  object_lock_enabled         = false
  region                      = "eu-west-1"
  tags = {
    Name    = "tfimport-test"
    purpose = "tfimport-test"
  }
  tags_all = {
    Name    = "tfimport-test"
    purpose = "tfimport-test"
  }
  grant {
    id          = "0000000000000000000000000000000000000000000000000000000000000000"
    permissions = ["FULL_CONTROL"]
    type        = "CanonicalUser"
    uri         = ""
  }
  server_side_encryption_configuration {
    rule {
      bucket_key_enabled = false
      apply_server_side_encryption_by_default {
        kms_master_key_id = ""
        sse_algorithm     = "AES256"
      }
    }
  }
  versioning {
    enabled    = false
    mfa_delete = false
  }
}
