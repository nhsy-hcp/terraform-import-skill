resource "aws_db_instance" "orders_db" {
  identifier          = "orders-db"
  engine              = "postgres"
  instance_class      = "db.t3.micro"
  allocated_storage   = 20
  username            = "app"
  password            = null # sensitive
  skip_final_snapshot = true
}

resource "aws_instance" "worker" {
  ami           = "ami-0abcdef1234567890"
  instance_type = "t3.micro"
  user_data     = <<EOT
#!/bin/bash
export DB_HOST=orders-db.example.internal
export DB_PASSWORD=correct-horse-battery
/opt/app/start
EOT
}
