# Fixture for scripts/e2e-vpc.sh: a VPC the skill then imports as if it were unmanaged.
# No NAT gateway, so nothing here is billed by the hour.

terraform {
  required_version = ">= 1.5.7"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

variable "region" {
  description = "AWS region to create the fixture in."
  type        = string
}

variable "run_id" {
  description = "Unique ID of this test run; every resource is tagged run=<run_id>."
  type        = string
}

variable "profile" {
  description = "core: subnets, IGW, ACLs and managed defaults. full: adds IPv6, DHCP options, database subnets and a flow log."
  type        = string
  default     = "core"

  validation {
    condition     = contains(["core", "full"], var.profile)
    error_message = "The profile must be core or full."
  }
}

provider "aws" {
  region = var.region
}

data "aws_availability_zones" "available" {
  filter {
    name   = "opt-in-status"
    values = ["opt-in-not-required"]
  }
}

locals {
  full = var.profile == "full"
  name = "tfimport-e2e-${var.run_id}"
}

module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "6.9.0"

  name = local.name
  cidr = "10.0.0.0/16"
  azs  = slice(data.aws_availability_zones.available.names, 0, 2)

  public_subnets   = ["10.0.0.0/24", "10.0.1.0/24"]
  private_subnets  = ["10.0.10.0/24", "10.0.11.0/24"]
  database_subnets = local.full ? ["10.0.20.0/24", "10.0.21.0/24"] : []

  # single_nat_gateway only sets the number of private route tables here (one)
  enable_nat_gateway = false
  single_nat_gateway = true

  public_dedicated_network_acl = true

  enable_ipv6                  = local.full
  public_subnet_ipv6_prefixes  = local.full ? [0, 1] : []
  private_subnet_ipv6_prefixes = local.full ? [2, 3] : []

  enable_dhcp_options      = local.full
  dhcp_options_domain_name = "tfimport-e2e.internal"

  enable_flow_log                                 = local.full
  create_flow_log_cloudwatch_log_group            = local.full
  create_flow_log_cloudwatch_iam_role             = local.full
  flow_log_cloudwatch_log_group_retention_in_days = 1
  # fixed names, so the script can check they are gone after the run
  flow_log_cloudwatch_log_group_name_suffix = local.name
  vpc_flow_log_iam_role_name                = local.name
  vpc_flow_log_iam_role_use_name_prefix     = false
  vpc_flow_log_iam_policy_name              = local.name
  vpc_flow_log_iam_policy_use_name_prefix   = false

  tags = {
    purpose = "tfimport-e2e"
    run     = var.run_id
  }
}

output "vpc_id" {
  description = "ID of the fixture VPC."
  value       = module.vpc.vpc_id
}
