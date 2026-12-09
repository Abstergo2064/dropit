variable "my_ip" {
  description = "Your public IP in CIDR form"
  type        = string
}

variable "aws_region" {
  description = "AWS deployment region"
  type        = string
  default     = "ap-south-1"
}

variable "instance_type" {
  description = "EC2 instance type"
  type        = string
  default     = "t3.small"
}

variable "ami_id" {
  description = "Ubuntu AMI ID for the selected AWS region"
  type        = string
}
