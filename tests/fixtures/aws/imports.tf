import {
  to = aws_vpc.main_vpc
  id = "vpc-0abc1234"
}

import {
  to = aws_subnet.private_a
  id = "subnet-0def5678"
}

import {
  to = aws_security_group.web
  id = "sg-0aa11bb22"
}

import {
  to = aws_iam_policy.app
  id = "arn:aws:iam::123456789012:policy/app"
}

import {
  to = aws_instance.web_1
  id = "i-0123456789abcdef0"
}
