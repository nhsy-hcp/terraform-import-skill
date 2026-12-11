resource "aws_vpc" "main_vpc" {
  assign_generated_ipv6_cidr_block = false
  cidr_block                       = "10.0.0.0/16"
  tags = {
    Name = "main-vpc"
  }
}

resource "aws_subnet" "private_a" {
  cidr_block = "10.0.1.0/24"
  tags = {
    Name   = "private-a"
    Parent = "vpc-0abc1234"
  }
  vpc_id = aws_vpc.main_vpc.id
}

resource "aws_security_group" "web" {
  description = "allow web from vpc-0abc1234"
  name        = "web"
  vpc_id      = aws_vpc.main_vpc.id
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

resource "aws_instance" "web_1" {
  ami                    = "ami-0abcdef1234567890"
  instance_type          = "t3.micro"
  subnet_id              = aws_subnet.private_a.id
  user_data              = <<EOT
#!/bin/bash
echo "subnet-0def5678"
EOT
  vpc_security_group_ids = [aws_security_group.web.id]
  root_block_device {
    volume_size = 8
  }
}

resource "aws_iam_policy" "app" {
  name   = "app"
  policy = "{}"
}

resource "aws_iam_role" "app_role" {
  name                 = "app-role"
  assume_role_policy   = "{}"
  managed_policy_arns  = [aws_iam_policy.app.arn]
}

resource "aws_db_instance" "orders_db" {
  identifier = "orders-db"
  password   = null # sensitive
}
