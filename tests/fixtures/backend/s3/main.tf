resource "aws_vpc" "main" {
  cidr_block = "10.0.0.0/16"
}

import {
  to = aws_subnet.private_a
  id = "subnet-0def5678"
}
