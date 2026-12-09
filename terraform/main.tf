terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

resource "aws_key_pair" "dropit" {
  key_name   = "dropit-key"
  public_key = file(pathexpand("~/.ssh/id_ed25519.pub"))
}

resource "aws_security_group" "dropit" {
  name = "dropit-sg"

  ingress {
    description = "SSH - my IP only"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.my_ip]
  }

  ingress {
    description = "Nagios dashboard - my IP only"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = [var.my_ip]
  }

  ingress {
    description = "DropIt app"
    from_port   = 8080
    to_port     = 8080
    protocol    = "tcp"
    cidr_blocks = [var.my_ip]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "dropit" {
  ami                    = var.ami_id
  instance_type          = var.instance_type
  key_name               = aws_key_pair.dropit.key_name
  vpc_security_group_ids = [aws_security_group.dropit.id]

  root_block_device {
    volume_size = 20
  }

  tags = {
    Name = "dropit-server"
  }
}

resource "local_file" "ansible_inventory" {
  filename = "${path.module}/../ansible/inventory.ini"
  content  = templatefile("${path.module}/inventory.tpl", {
    ip = aws_instance.dropit.public_ip
  })
}
