resource "aws_egress_only_internet_gateway" "tfimport_e2e_demo" {
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_route_table" "tfimport_e2e_demo_private" {
  propagating_vgws = []
  route = [{
    carrier_gateway_id         = null
    cidr_block                 = null
    core_network_arn           = null
    destination_prefix_list_id = null
    egress_only_gateway_id     = aws_egress_only_internet_gateway.tfimport_e2e_demo.id
    gateway_id                 = null
    ipv6_cidr_block            = "::/0"
    local_gateway_id           = null
    nat_gateway_id             = null
    network_interface_id       = null
    odb_network_arn            = null
    transit_gateway_id         = null
    vpc_endpoint_id            = null
    vpc_peering_connection_id  = null
  }]
  tags = {
    Name    = "tfimport-e2e-demo-private"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_cloudwatch_log_group" "tfimport_e2e_demo" {
  deletion_protection_enabled = false
  kms_key_id                  = ""
  log_group_class             = "STANDARD"
  name                        = "/aws/vpc-flow-log/tfimport-e2e-demo"
  retention_in_days           = 1
  skip_destroy                = false
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

resource "aws_subnet" "tfimport_e2e_demo_db_eu_west_1a" {
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1a"
  cidr_block                                     = "10.0.20.0/24"
  enable_dns64                                   = false
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = false
  ipv6_native                                    = false
  map_public_ip_on_launch                        = false
  private_dns_hostname_type_on_launch            = "ip-name"
  tags = {
    Name    = "tfimport-e2e-demo-db-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_vpc_dhcp_options_association" "tfimport_e2e_demo" {
  dhcp_options_id = aws_vpc_dhcp_options.tfimport_e2e_demo.id
  vpc_id          = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_route_table_association" "tfimport_e2e_demo_db_eu_west_1b" {
  route_table_id = aws_route_table.tfimport_e2e_demo_private.id
  subnet_id      = aws_subnet.tfimport_e2e_demo_db_eu_west_1b.id
}

resource "aws_default_route_table" "tfimport_e2e_demo_default" {
  default_route_table_id = "rtb-00000000000000008"
  propagating_vgws       = []
  route                  = []
  tags = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

resource "aws_db_subnet_group" "tfimport_e2e_demo" {
  description             = "Database subnet group for tfimport-e2e-demo"
  name                    = "tfimport-e2e-demo"
  subnet_ids              = [aws_subnet.tfimport_e2e_demo_db_eu_west_1a.id, aws_subnet.tfimport_e2e_demo_db_eu_west_1b.id]
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

resource "aws_route_table_association" "tfimport_e2e_demo_public_eu_west_1b" {
  route_table_id = aws_route_table.tfimport_e2e_demo_public.id
  subnet_id      = aws_subnet.tfimport_e2e_demo_public_eu_west_1b.id
}

resource "aws_flow_log" "fl_00000000000000017" {
  deliver_cross_account_role = ""
  iam_role_arn               = "arn:aws:iam::123456789012:role/tfimport-e2e-demo"
  log_destination            = "arn:aws:logs:eu-west-1:123456789012:log-group:/aws/vpc-flow-log/tfimport-e2e-demo"
  log_destination_type       = "cloud-watch-logs"
  log_format                 = "$${version} $${account-id} $${interface-id} $${srcaddr} $${dstaddr} $${srcport} $${dstport} $${protocol} $${packets} $${bytes} $${start} $${end} $${action} $${log-status}"
  max_aggregation_interval   = 600
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  traffic_type                  = "ALL"
  vpc_id                        = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_subnet" "tfimport_e2e_demo_db_eu_west_1b" {
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1b"
  cidr_block                                     = "10.0.21.0/24"
  enable_dns64                                   = false
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = false
  ipv6_native                                    = false
  map_public_ip_on_launch                        = false
  private_dns_hostname_type_on_launch            = "ip-name"
  tags = {
    Name    = "tfimport-e2e-demo-db-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_subnet" "tfimport_e2e_demo_public_eu_west_1b" {
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1b"
  cidr_block                                     = "10.0.1.0/24"
  enable_dns64                                   = true
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  ipv6_cidr_block                                = "2001:db8:1234:1a01::/64"
  ipv6_native                                    = false
  map_public_ip_on_launch                        = false
  private_dns_hostname_type_on_launch            = "ip-name"
  tags = {
    Name    = "tfimport-e2e-demo-public-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_default_security_group" "tfimport_e2e_demo_default" {
  egress                 = []
  ingress                = []
  tags = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_subnet" "tfimport_e2e_demo_private_eu_west_1b" {
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1b"
  cidr_block                                     = "10.0.11.0/24"
  enable_dns64                                   = true
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  ipv6_cidr_block                                = "2001:db8:1234:1a03::/64"
  ipv6_native                                    = false
  map_public_ip_on_launch                        = false
  private_dns_hostname_type_on_launch            = "ip-name"
  tags = {
    Name    = "tfimport-e2e-demo-private-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_subnet" "tfimport_e2e_demo_private_eu_west_1a" {
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1a"
  cidr_block                                     = "10.0.10.0/24"
  enable_dns64                                   = true
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  ipv6_cidr_block                                = "2001:db8:1234:1a02::/64"
  ipv6_native                                    = false
  map_public_ip_on_launch                        = false
  private_dns_hostname_type_on_launch            = "ip-name"
  tags = {
    Name    = "tfimport-e2e-demo-private-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_network_acl" "tfimport_e2e_demo_public" {
  egress = [{
    action          = "allow"
    cidr_block      = "0.0.0.0/0"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    ipv6_cidr_block = null
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }]
  ingress = [{
    action          = "allow"
    cidr_block      = "0.0.0.0/0"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    ipv6_cidr_block = null
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }]
  subnet_ids = [aws_subnet.tfimport_e2e_demo_public_eu_west_1b.id, aws_subnet.tfimport_e2e_demo_public_eu_west_1a.id]
  tags = {
    Name    = "tfimport-e2e-demo-public"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_route_table_association" "tfimport_e2e_demo_private_eu_west_1b" {
  route_table_id = aws_route_table.tfimport_e2e_demo_private.id
  subnet_id      = aws_subnet.tfimport_e2e_demo_private_eu_west_1b.id
}

resource "aws_internet_gateway" "tfimport_e2e_demo" {
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_route_table_association" "tfimport_e2e_demo_private_eu_west_1a" {
  route_table_id = aws_route_table.tfimport_e2e_demo_private.id
  subnet_id      = aws_subnet.tfimport_e2e_demo_private_eu_west_1a.id
}

resource "aws_route_table_association" "tfimport_e2e_demo_db_eu_west_1a" {
  route_table_id = aws_route_table.tfimport_e2e_demo_private.id
  subnet_id      = aws_subnet.tfimport_e2e_demo_db_eu_west_1a.id
}

resource "aws_default_network_acl" "tfimport_e2e_demo_default" {
  default_network_acl_id = "acl-00000000000000019"
  subnet_ids             = [aws_subnet.tfimport_e2e_demo_private_eu_west_1b.id, aws_subnet.tfimport_e2e_demo_private_eu_west_1a.id, aws_subnet.tfimport_e2e_demo_db_eu_west_1a.id, aws_subnet.tfimport_e2e_demo_db_eu_west_1b.id]
  tags = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  egress {
    action          = "allow"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    ipv6_cidr_block = "::/0"
    protocol        = "-1"
    rule_no         = 101
    to_port         = 0
  }
  egress {
    action          = "allow"
    cidr_block      = "0.0.0.0/0"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }
  ingress {
    action          = "allow"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    ipv6_cidr_block = "::/0"
    protocol        = "-1"
    rule_no         = 101
    to_port         = 0
  }
  ingress {
    action          = "allow"
    cidr_block      = "0.0.0.0/0"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }
}

resource "aws_subnet" "tfimport_e2e_demo_public_eu_west_1a" {
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1a"
  cidr_block                                     = "10.0.0.0/24"
  enable_dns64                                   = true
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  ipv6_cidr_block                                = "2001:db8:1234:1a00::/64"
  ipv6_native                                    = false
  map_public_ip_on_launch                        = false
  private_dns_hostname_type_on_launch            = "ip-name"
  tags = {
    Name    = "tfimport-e2e-demo-public-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_route_table" "tfimport_e2e_demo_public" {
  propagating_vgws = []
  route = [{
    carrier_gateway_id         = null
    cidr_block                 = null
    core_network_arn           = null
    destination_prefix_list_id = null
    egress_only_gateway_id     = null
    gateway_id                 = aws_internet_gateway.tfimport_e2e_demo.id
    ipv6_cidr_block            = "::/0"
    local_gateway_id           = null
    nat_gateway_id             = null
    network_interface_id       = null
    odb_network_arn            = null
    transit_gateway_id         = null
    vpc_endpoint_id            = null
    vpc_peering_connection_id  = null
    }, {
    carrier_gateway_id         = null
    cidr_block                 = "0.0.0.0/0"
    core_network_arn           = null
    destination_prefix_list_id = null
    egress_only_gateway_id     = null
    gateway_id                 = aws_internet_gateway.tfimport_e2e_demo.id
    ipv6_cidr_block            = null
    local_gateway_id           = null
    nat_gateway_id             = null
    network_interface_id       = null
    odb_network_arn            = null
    transit_gateway_id         = null
    vpc_endpoint_id            = null
    vpc_peering_connection_id  = null
  }]
  tags = {
    Name    = "tfimport-e2e-demo-public"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = aws_vpc.tfimport_e2e_demo.id
}

resource "aws_vpc_dhcp_options" "tfimport_e2e_demo" {
  domain_name                       = "tfimport-e2e.internal"
  domain_name_servers               = ["AmazonProvidedDNS"]
  ipv6_address_preferred_lease_time = ""
  netbios_name_servers              = []
  netbios_node_type                 = ""
  ntp_servers                       = []
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

resource "aws_route_table_association" "tfimport_e2e_demo_public_eu_west_1a" {
  route_table_id = aws_route_table.tfimport_e2e_demo_public.id
  subnet_id      = aws_subnet.tfimport_e2e_demo_public_eu_west_1a.id
}

resource "aws_iam_role_policy_attachment" "tfimport_e2e_demo_tfimport_e2e_demo" {
  policy_arn = aws_iam_policy.tfimport_e2e_demo.arn
  role       = aws_iam_role.tfimport_e2e_demo.name
}

resource "aws_iam_policy" "tfimport_e2e_demo" {
  description                       = ""
  name                              = "tfimport-e2e-demo"
  path                              = "/"
  policy = jsonencode({
    Statement = [{
      Action   = ["logs:PutLogEvents", "logs:CreateLogStream"]
      Effect   = "Allow"
      Resource = "arn:aws:logs:eu-west-1:123456789012:log-group:/aws/vpc-flow-log/tfimport-e2e-demo:*"
      Sid      = "AWSVPCFlowLogsPushToCloudWatch"
      }, {
      Action   = ["logs:DescribeLogStreams", "logs:DescribeLogGroups"]
      Effect   = "Allow"
      Resource = "arn:aws:logs:eu-west-1:123456789012:log-group:/aws/vpc-flow-log/tfimport-e2e-demo"
      Sid      = "AWSVPCFlowLogsDescribeCloudWatchLogGroups"
    }]
    Version = "2012-10-17"
  })
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

resource "aws_vpc" "tfimport_e2e_demo" {
  assign_generated_ipv6_cidr_block     = true
  cidr_block                           = "10.0.0.0/16"
  enable_dns_hostnames                 = true
  enable_dns_support                   = true
  enable_network_address_usage_metrics = false
  instance_tenancy                     = "default"
  ipv6_cidr_block_network_border_group = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

resource "aws_iam_role" "tfimport_e2e_demo" {
  assume_role_policy = jsonencode({
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "vpc-flow-logs.amazonaws.com"
      }
      Sid = "AWSVPCFlowLogsAssumeRole"
    }]
    Version = "2012-10-17"
  })
  description           = ""
  force_detach_policies = false
  max_session_duration  = 3600
  name                  = "tfimport-e2e-demo"
  path                  = "/"
  permissions_boundary  = ""
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}
