resource "aws_s3_bucket" "tfimport_test" {
  bucket                      = "example-import-bucket"
  bucket_namespace            = "global"
  force_destroy               = false
  object_lock_enabled         = false
  region                      = "eu-west-1"
  tags = {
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
