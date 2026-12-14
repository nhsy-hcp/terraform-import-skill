terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "eu-west-1"
}

resource "aws_vpc" "main" {
  cidr_block = "10.0.0.0/16"
  tags       = { Name = "shop" }
}

resource "aws_subnet" "private" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.0.1.0/24"
  tags       = { Name = "shop-private-a" }
}

resource "aws_vpc_dhcp_options" "main" {
  domain_name = "shop.internal"
  tags        = { Name = "shop" }
}

resource "aws_s3_bucket" "assets" {
  bucket = "demo-shop-assets"
  tags   = { Name = "shop-assets" }
}

resource "aws_cloudwatch_log_group" "web" {
  name = "/shop/web"
}
