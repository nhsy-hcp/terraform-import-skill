terraform {
  required_version = ">= 1.5.0"

  backend "s3" {
    bucket = "example-tf-state"
    key    = "app/terraform.tfstate"
    region = "eu-west-1"
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source = "hashicorp/random"
    }
  }
}
