# __generated__ by Terraform
# Please review these resources and move them into your main configuration files.

# __generated__ by Terraform from "vpc-0abc1234"
resource "aws_vpc" "main_vpc" {
  assign_generated_ipv6_cidr_block = false
  cidr_block                       = "10.0.0.0/16"
  ipv4_ipam_pool_id                = null
  tags = {
    Name = "main-vpc"
  }
}

# __generated__ by Terraform from "subnet-0def5678"
resource "aws_subnet" "private_a" {
  cidr_block = "10.0.1.0/24"
  tags = {
    Name   = "private-a"
    Parent = "vpc-0abc1234"
  }
  vpc_id = "vpc-0abc1234"
}

# __generated__ by Terraform from "sg-0aa11bb22"
resource "aws_security_group" "web" {
  description = "allow web from vpc-0abc1234"
  name        = "web"
  vpc_id      = "vpc-0abc1234"
  ingress = [{
    cidr_blocks     = ["0.0.0.0/0"]
    from_port       = 443
    security_groups = []
    to_port         = 443
    protocol        = "tcp"
    description     = null
    self            = false
  }]
}

# __generated__ by Terraform from "i-0123456789abcdef0"
resource "aws_instance" "web_1" {
  ami                    = "ami-0abcdef1234567890"
  instance_type          = "t3.micro"
  ipv6_address_count     = 0
  ipv6_addresses         = []
  subnet_id              = "subnet-0def5678"
  user_data              = <<EOT
#!/bin/bash
echo "subnet-0def5678"
EOT
  vpc_security_group_ids = ["sg-0aa11bb22"]
  iam_instance_profile   = null
  root_block_device {
    volume_size = 8
    kms_key_id  = null
  }
}

# __generated__ by Terraform from "arn:aws:iam::123456789012:policy/app"
resource "aws_iam_policy" "app" {
  name   = "app"
  policy = "{}"
}

# __generated__ by Terraform from "app-role"
resource "aws_iam_role" "app_role" {
  name                 = "app-role"
  assume_role_policy   = "{}"
  managed_policy_arns  = ["arn:aws:iam::123456789012:policy/app"]
  permissions_boundary = null
}

# __generated__ by Terraform from "orders-db"
resource "aws_db_instance" "orders_db" {
  identifier = "orders-db"
  password   = null # sensitive
}
