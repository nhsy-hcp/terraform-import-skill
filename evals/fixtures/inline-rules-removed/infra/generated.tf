resource "aws_security_group" "web" {
  description = "web tier"
  name        = "web"
  tags = {
    Name = "web"
  }
  vpc_id = "vpc-0abc1234"
}

resource "aws_vpc_security_group_ingress_rule" "web_ingress_tcp_443" {
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  ip_protocol       = "tcp"
  security_group_id = aws_security_group.web.id
  to_port           = 443
}

resource "aws_vpc_security_group_ingress_rule" "web_ingress_tcp_22" {
  cidr_ipv4         = "10.0.0.0/8"
  from_port         = 22
  ip_protocol       = "tcp"
  security_group_id = aws_security_group.web.id
  to_port           = 22
}

resource "aws_vpc_security_group_egress_rule" "web_egress_all" {
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
  security_group_id = aws_security_group.web.id
}
