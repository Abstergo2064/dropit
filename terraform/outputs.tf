output "server_ip" {
  description = "Public IP address of the DropIt EC2 instance"
  value       = aws_instance.dropit.public_ip
}
