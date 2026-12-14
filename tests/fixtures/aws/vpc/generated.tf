# __generated__ by Terraform
# Please review these resources and move them into your main configuration files.

# __generated__ by Terraform
resource "aws_egress_only_internet_gateway" "tfimport_e2e_demo" {
  id     = "eigw-00000000000000001"
  region = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_route_table" "tfimport_e2e_demo_private" {
  arn              = "arn:aws:ec2:eu-west-1:123456789012:route-table/rtb-00000000000000003"
  id               = "rtb-00000000000000003"
  owner_id         = "123456789012"
  propagating_vgws = []
  region           = "eu-west-1"
  route = [{
    carrier_gateway_id         = ""
    cidr_block                 = ""
    core_network_arn           = ""
    destination_prefix_list_id = ""
    egress_only_gateway_id     = "eigw-00000000000000001"
    gateway_id                 = ""
    ipv6_cidr_block            = "::/0"
    local_gateway_id           = ""
    nat_gateway_id             = ""
    network_interface_id       = ""
    odb_network_arn            = ""
    transit_gateway_id         = ""
    vpc_endpoint_id            = ""
    vpc_peering_connection_id  = ""
  }]
  tags = {
    Name    = "tfimport-e2e-demo-private"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-private"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_cloudwatch_log_group" "tfimport_e2e_demo" {
  arn                         = "arn:aws:logs:eu-west-1:123456789012:log-group:/aws/vpc-flow-log/tfimport-e2e-demo"
  deletion_protection_enabled = false
  id                          = "/aws/vpc-flow-log/tfimport-e2e-demo"
  kms_key_id                  = ""
  log_group_class             = "STANDARD"
  name                        = "/aws/vpc-flow-log/tfimport-e2e-demo"
  name_prefix                 = ""
  region                      = "eu-west-1"
  retention_in_days           = 1
  skip_destroy                = false
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

# __generated__ by Terraform
resource "aws_subnet" "tfimport_e2e_demo_db_eu_west_1a" {
  arn                                            = "arn:aws:ec2:eu-west-1:123456789012:subnet/subnet-00000000000000004"
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1a"
  availability_zone_id                           = "euw1-az3"
  cidr_block                                     = "10.0.20.0/24"
  customer_owned_ipv4_pool                       = ""
  enable_dns64                                   = false
  enable_lni_at_device_index                     = 0
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = false
  id                                             = "subnet-00000000000000004"
  ipv4_ipam_pool_id                              = null
  ipv4_netmask_length                            = null
  ipv6_cidr_block                                = ""
  ipv6_cidr_block_association_id                 = ""
  ipv6_ipam_pool_id                              = null
  ipv6_native                                    = false
  ipv6_netmask_length                            = null
  map_customer_owned_ip_on_launch                = false
  map_public_ip_on_launch                        = false
  network_firewall_connectivity_type             = ""
  outpost_arn                                    = ""
  owner_id                                       = "123456789012"
  private_dns_hostname_type_on_launch            = "ip-name"
  region                                         = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo-db-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-db-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_vpc_dhcp_options_association" "tfimport_e2e_demo" {
  dhcp_options_id = "dopt-00000000000000005"
  id              = "dopt-00000000000000005-vpc-00000000000000002"
  region          = "eu-west-1"
  vpc_id          = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_route_table_association" "tfimport_e2e_demo_db_eu_west_1b" {
  gateway_id     = ""
  id             = "rtbassoc-00000000000000006"
  region         = "eu-west-1"
  route_table_id = "rtb-00000000000000003"
  subnet_id      = "subnet-00000000000000007"
}

# __generated__ by Terraform
resource "aws_default_route_table" "tfimport_e2e_demo_default" {
  arn                    = "arn:aws:ec2:eu-west-1:123456789012:route-table/rtb-00000000000000008"
  default_route_table_id = "rtb-00000000000000008"
  id                     = "rtb-00000000000000008"
  owner_id               = "123456789012"
  propagating_vgws       = []
  region                 = "eu-west-1"
  route                  = []
  tags = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_db_subnet_group" "tfimport_e2e_demo" {
  arn                     = "arn:aws:rds:eu-west-1:123456789012:subgrp:tfimport-e2e-demo"
  description             = "Database subnet group for tfimport-e2e-demo"
  id                      = "tfimport-e2e-demo"
  name                    = "tfimport-e2e-demo"
  name_prefix             = ""
  region                  = "eu-west-1"
  subnet_ids              = ["subnet-00000000000000004", "subnet-00000000000000007"]
  supported_network_types = ["IPV4"]
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_route_table_association" "tfimport_e2e_demo_public_eu_west_1b" {
  gateway_id     = ""
  id             = "rtbassoc-00000000000000009"
  region         = "eu-west-1"
  route_table_id = "rtb-0000000000000000a"
  subnet_id      = "subnet-0000000000000000b"
}

# __generated__ by Terraform
resource "aws_flow_log" "fl_00000000000000017" {
  arn                        = "arn:aws:ec2:eu-west-1:123456789012:vpc-flow-log/fl-0000000000000000c"
  deliver_cross_account_role = ""
  eni_id                     = null
  iam_role_arn               = "arn:aws:iam::123456789012:role/tfimport-e2e-demo"
  id                         = "fl-0000000000000000c"
  log_destination            = "arn:aws:logs:eu-west-1:123456789012:log-group:/aws/vpc-flow-log/tfimport-e2e-demo"
  log_destination_type       = "cloud-watch-logs"
  log_format                 = "$${version} $${account-id} $${interface-id} $${srcaddr} $${dstaddr} $${srcport} $${dstport} $${protocol} $${packets} $${bytes} $${start} $${end} $${action} $${log-status}"
  max_aggregation_interval   = 600
  region                     = "eu-west-1"
  regional_nat_gateway_id    = null
  subnet_id                  = null
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  traffic_type                  = "ALL"
  transit_gateway_attachment_id = null
  transit_gateway_id            = null
  vpc_id                        = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_subnet" "tfimport_e2e_demo_db_eu_west_1b" {
  arn                                            = "arn:aws:ec2:eu-west-1:123456789012:subnet/subnet-00000000000000007"
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1b"
  availability_zone_id                           = "euw1-az1"
  cidr_block                                     = "10.0.21.0/24"
  customer_owned_ipv4_pool                       = ""
  enable_dns64                                   = false
  enable_lni_at_device_index                     = 0
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = false
  id                                             = "subnet-00000000000000007"
  ipv4_ipam_pool_id                              = null
  ipv4_netmask_length                            = null
  ipv6_cidr_block                                = ""
  ipv6_cidr_block_association_id                 = ""
  ipv6_ipam_pool_id                              = null
  ipv6_native                                    = false
  ipv6_netmask_length                            = null
  map_customer_owned_ip_on_launch                = false
  map_public_ip_on_launch                        = false
  network_firewall_connectivity_type             = ""
  outpost_arn                                    = ""
  owner_id                                       = "123456789012"
  private_dns_hostname_type_on_launch            = "ip-name"
  region                                         = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo-db-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-db-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_subnet" "tfimport_e2e_demo_public_eu_west_1b" {
  arn                                            = "arn:aws:ec2:eu-west-1:123456789012:subnet/subnet-0000000000000000b"
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1b"
  availability_zone_id                           = "euw1-az1"
  cidr_block                                     = "10.0.1.0/24"
  customer_owned_ipv4_pool                       = ""
  enable_dns64                                   = true
  enable_lni_at_device_index                     = 0
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  id                                             = "subnet-0000000000000000b"
  ipv4_ipam_pool_id                              = null
  ipv4_netmask_length                            = null
  ipv6_cidr_block                                = "2001:db8:1234:1a01::/64"
  ipv6_cidr_block_association_id                 = "subnet-cidr-assoc-0000000000000000d"
  ipv6_ipam_pool_id                              = null
  ipv6_native                                    = false
  ipv6_netmask_length                            = null
  map_customer_owned_ip_on_launch                = false
  map_public_ip_on_launch                        = false
  network_firewall_connectivity_type             = ""
  outpost_arn                                    = ""
  owner_id                                       = "123456789012"
  private_dns_hostname_type_on_launch            = "ip-name"
  region                                         = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo-public-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-public-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_default_security_group" "tfimport_e2e_demo_default" {
  arn                    = "arn:aws:ec2:eu-west-1:123456789012:security-group/sg-0000000000000000e"
  description            = "default VPC security group"
  egress                 = []
  id                     = "sg-0000000000000000e"
  ingress                = []
  name                   = "default"
  name_prefix            = ""
  owner_id               = "123456789012"
  region                 = "eu-west-1"
  revoke_rules_on_delete = null
  tags = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_subnet" "tfimport_e2e_demo_private_eu_west_1b" {
  arn                                            = "arn:aws:ec2:eu-west-1:123456789012:subnet/subnet-0000000000000000f"
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1b"
  availability_zone_id                           = "euw1-az1"
  cidr_block                                     = "10.0.11.0/24"
  customer_owned_ipv4_pool                       = ""
  enable_dns64                                   = true
  enable_lni_at_device_index                     = 0
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  id                                             = "subnet-0000000000000000f"
  ipv4_ipam_pool_id                              = null
  ipv4_netmask_length                            = null
  ipv6_cidr_block                                = "2001:db8:1234:1a03::/64"
  ipv6_cidr_block_association_id                 = "subnet-cidr-assoc-00000000000000010"
  ipv6_ipam_pool_id                              = null
  ipv6_native                                    = false
  ipv6_netmask_length                            = null
  map_customer_owned_ip_on_launch                = false
  map_public_ip_on_launch                        = false
  network_firewall_connectivity_type             = ""
  outpost_arn                                    = ""
  owner_id                                       = "123456789012"
  private_dns_hostname_type_on_launch            = "ip-name"
  region                                         = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo-private-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-private-eu-west-1b"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_subnet" "tfimport_e2e_demo_private_eu_west_1a" {
  arn                                            = "arn:aws:ec2:eu-west-1:123456789012:subnet/subnet-00000000000000011"
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1a"
  availability_zone_id                           = "euw1-az3"
  cidr_block                                     = "10.0.10.0/24"
  customer_owned_ipv4_pool                       = ""
  enable_dns64                                   = true
  enable_lni_at_device_index                     = 0
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  id                                             = "subnet-00000000000000011"
  ipv4_ipam_pool_id                              = null
  ipv4_netmask_length                            = null
  ipv6_cidr_block                                = "2001:db8:1234:1a02::/64"
  ipv6_cidr_block_association_id                 = "subnet-cidr-assoc-00000000000000012"
  ipv6_ipam_pool_id                              = null
  ipv6_native                                    = false
  ipv6_netmask_length                            = null
  map_customer_owned_ip_on_launch                = false
  map_public_ip_on_launch                        = false
  network_firewall_connectivity_type             = ""
  outpost_arn                                    = ""
  owner_id                                       = "123456789012"
  private_dns_hostname_type_on_launch            = "ip-name"
  region                                         = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo-private-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-private-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_network_acl" "tfimport_e2e_demo_public" {
  arn = "arn:aws:ec2:eu-west-1:123456789012:network-acl/acl-00000000000000013"
  egress = [{
    action          = "allow"
    cidr_block      = "0.0.0.0/0"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    ipv6_cidr_block = ""
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }]
  id = "acl-00000000000000013"
  ingress = [{
    action          = "allow"
    cidr_block      = "0.0.0.0/0"
    from_port       = 0
    icmp_code       = 0
    icmp_type       = 0
    ipv6_cidr_block = ""
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }]
  owner_id   = "123456789012"
  region     = "eu-west-1"
  subnet_ids = ["subnet-0000000000000000b", "subnet-00000000000000014"]
  tags = {
    Name    = "tfimport-e2e-demo-public"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-public"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_route_table_association" "tfimport_e2e_demo_private_eu_west_1b" {
  gateway_id     = ""
  id             = "rtbassoc-00000000000000015"
  region         = "eu-west-1"
  route_table_id = "rtb-00000000000000003"
  subnet_id      = "subnet-0000000000000000f"
}

# __generated__ by Terraform
resource "aws_internet_gateway" "tfimport_e2e_demo" {
  arn      = "arn:aws:ec2:eu-west-1:123456789012:internet-gateway/igw-00000000000000016"
  id       = "igw-00000000000000016"
  owner_id = "123456789012"
  region   = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_route_table_association" "tfimport_e2e_demo_private_eu_west_1a" {
  gateway_id     = ""
  id             = "rtbassoc-00000000000000017"
  region         = "eu-west-1"
  route_table_id = "rtb-00000000000000003"
  subnet_id      = "subnet-00000000000000011"
}

# __generated__ by Terraform
resource "aws_route_table_association" "tfimport_e2e_demo_db_eu_west_1a" {
  gateway_id     = ""
  id             = "rtbassoc-00000000000000018"
  region         = "eu-west-1"
  route_table_id = "rtb-00000000000000003"
  subnet_id      = "subnet-00000000000000004"
}

# __generated__ by Terraform
resource "aws_default_network_acl" "tfimport_e2e_demo_default" {
  arn                    = "arn:aws:ec2:eu-west-1:123456789012:network-acl/acl-00000000000000019"
  default_network_acl_id = "acl-00000000000000019"
  id                     = "acl-00000000000000019"
  owner_id               = "123456789012"
  region                 = "eu-west-1"
  subnet_ids             = ["subnet-0000000000000000f", "subnet-00000000000000011", "subnet-00000000000000004", "subnet-00000000000000007"]
  tags = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-default"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
  egress {
    action          = "allow"
    cidr_block      = ""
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
    ipv6_cidr_block = ""
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }
  ingress {
    action          = "allow"
    cidr_block      = ""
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
    ipv6_cidr_block = ""
    protocol        = "-1"
    rule_no         = 100
    to_port         = 0
  }
}

# __generated__ by Terraform
resource "aws_subnet" "tfimport_e2e_demo_public_eu_west_1a" {
  arn                                            = "arn:aws:ec2:eu-west-1:123456789012:subnet/subnet-00000000000000014"
  assign_ipv6_address_on_creation                = false
  availability_zone                              = "eu-west-1a"
  availability_zone_id                           = "euw1-az3"
  cidr_block                                     = "10.0.0.0/24"
  customer_owned_ipv4_pool                       = ""
  enable_dns64                                   = true
  enable_lni_at_device_index                     = 0
  enable_resource_name_dns_a_record_on_launch    = false
  enable_resource_name_dns_aaaa_record_on_launch = true
  id                                             = "subnet-00000000000000014"
  ipv4_ipam_pool_id                              = null
  ipv4_netmask_length                            = null
  ipv6_cidr_block                                = "2001:db8:1234:1a00::/64"
  ipv6_cidr_block_association_id                 = "subnet-cidr-assoc-0000000000000001a"
  ipv6_ipam_pool_id                              = null
  ipv6_native                                    = false
  ipv6_netmask_length                            = null
  map_customer_owned_ip_on_launch                = false
  map_public_ip_on_launch                        = false
  network_firewall_connectivity_type             = ""
  outpost_arn                                    = ""
  owner_id                                       = "123456789012"
  private_dns_hostname_type_on_launch            = "ip-name"
  region                                         = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo-public-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-public-eu-west-1a"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_route_table" "tfimport_e2e_demo_public" {
  arn              = "arn:aws:ec2:eu-west-1:123456789012:route-table/rtb-0000000000000000a"
  id               = "rtb-0000000000000000a"
  owner_id         = "123456789012"
  propagating_vgws = []
  region           = "eu-west-1"
  route = [{
    carrier_gateway_id         = ""
    cidr_block                 = ""
    core_network_arn           = ""
    destination_prefix_list_id = ""
    egress_only_gateway_id     = ""
    gateway_id                 = "igw-00000000000000016"
    ipv6_cidr_block            = "::/0"
    local_gateway_id           = ""
    nat_gateway_id             = ""
    network_interface_id       = ""
    odb_network_arn            = ""
    transit_gateway_id         = ""
    vpc_endpoint_id            = ""
    vpc_peering_connection_id  = ""
    }, {
    carrier_gateway_id         = ""
    cidr_block                 = "0.0.0.0/0"
    core_network_arn           = ""
    destination_prefix_list_id = ""
    egress_only_gateway_id     = ""
    gateway_id                 = "igw-00000000000000016"
    ipv6_cidr_block            = ""
    local_gateway_id           = ""
    nat_gateway_id             = ""
    network_interface_id       = ""
    odb_network_arn            = ""
    transit_gateway_id         = ""
    vpc_endpoint_id            = ""
    vpc_peering_connection_id  = ""
  }]
  tags = {
    Name    = "tfimport-e2e-demo-public"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo-public"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  vpc_id = "vpc-00000000000000002"
}

# __generated__ by Terraform
resource "aws_vpc_dhcp_options" "tfimport_e2e_demo" {
  arn                               = "arn:aws:ec2:eu-west-1:123456789012:dhcp-options/dopt-00000000000000005"
  domain_name                       = "tfimport-e2e.internal"
  domain_name_servers               = ["AmazonProvidedDNS"]
  id                                = "dopt-00000000000000005"
  ipv6_address_preferred_lease_time = ""
  netbios_name_servers              = []
  netbios_node_type                 = ""
  ntp_servers                       = []
  owner_id                          = "123456789012"
  region                            = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

# __generated__ by Terraform
resource "aws_route_table_association" "tfimport_e2e_demo_public_eu_west_1a" {
  gateway_id     = ""
  id             = "rtbassoc-0000000000000001b"
  region         = "eu-west-1"
  route_table_id = "rtb-0000000000000000a"
  subnet_id      = "subnet-00000000000000014"
}

# __generated__ by Terraform
resource "aws_iam_role_policy_attachment" "tfimport_e2e_demo_tfimport_e2e_demo" {
  id         = "tfimport-e2e-demo/arn:aws:iam::123456789012:policy/tfimport-e2e-demo"
  policy_arn = "arn:aws:iam::123456789012:policy/tfimport-e2e-demo"
  role       = "tfimport-e2e-demo"
}

# __generated__ by Terraform
resource "aws_iam_policy" "tfimport_e2e_demo" {
  arn                               = "arn:aws:iam::123456789012:policy/tfimport-e2e-demo"
  attachment_count                  = 1
  delay_after_policy_creation_in_ms = null
  description                       = ""
  id                                = "arn:aws:iam::123456789012:policy/tfimport-e2e-demo"
  name                              = "tfimport-e2e-demo"
  name_prefix                       = ""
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
  policy_id = "ANPAEXAMPLEEXAMPLE001"
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

# __generated__ by Terraform
resource "aws_vpc" "tfimport_e2e_demo" {
  arn                                  = "arn:aws:ec2:eu-west-1:123456789012:vpc/vpc-00000000000000002"
  assign_generated_ipv6_cidr_block     = true
  cidr_block                           = "10.0.0.0/16"
  default_network_acl_id               = "acl-00000000000000019"
  default_route_table_id               = "rtb-00000000000000008"
  default_security_group_id            = "sg-0000000000000000e"
  dhcp_options_id                      = "dopt-00000000000000005"
  enable_dns_hostnames                 = true
  enable_dns_support                   = true
  enable_network_address_usage_metrics = false
  id                                   = "vpc-00000000000000002"
  instance_tenancy                     = "default"
  ipv4_ipam_pool_id                    = null
  ipv4_netmask_length                  = null
  ipv6_association_id                  = "vpc-cidr-assoc-0000000000000001c"
  ipv6_cidr_block                      = "2001:db8:1234:1a00::/56"
  ipv6_cidr_block_network_border_group = "eu-west-1"
  ipv6_ipam_pool_id                    = ""
  ipv6_netmask_length                  = 0
  main_route_table_id                  = "rtb-00000000000000008"
  network_firewall_association         = []
  owner_id                             = "123456789012"
  region                               = "eu-west-1"
  tags = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    Name    = "tfimport-e2e-demo"
    purpose = "tfimport-e2e"
    run     = "demo"
  }
}

# __generated__ by Terraform
resource "aws_iam_role" "tfimport_e2e_demo" {
  arn = "arn:aws:iam::123456789012:role/tfimport-e2e-demo"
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
  create_date           = "2026-12-14T10:44:24Z"
  description           = ""
  force_detach_policies = false
  id                    = "tfimport-e2e-demo"
  max_session_duration  = 3600
  name                  = "tfimport-e2e-demo"
  name_prefix           = ""
  path                  = "/"
  permissions_boundary  = ""
  tags = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  tags_all = {
    purpose = "tfimport-e2e"
    run     = "demo"
  }
  unique_id = "AROAEXAMPLEEXAMPLE001"
}
