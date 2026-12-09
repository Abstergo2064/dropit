# DropIt

DropIt is a small Flask web app for sharing files through temporary download links. Upload a file, get a link, and the file is deleted automatically after 24 hours.

The project also shows an end-to-end DevOps workflow: the infrastructure is created with **Terraform**, the server is configured with **Ansible**, and the app and server are watched by **Nagios**, all on a single AWS EC2 instance.

## Features

- Upload a file and receive a unique download link (random 256-bit URL token)
- Links expire after 24 hours; expired files are removed from disk and from the database
- 25 MB upload limit
- Files are stored under random names, so original filenames are never used on disk
- `/health` endpoint used by monitoring
- Runs under gunicorn as a locked-down systemd service (dedicated system user, `NoNewPrivileges`, `ProtectSystem=strict`, `PrivateTmp`)

## Architecture

```
 Terraform ──► AWS EC2 (Ubuntu) + key pair + security group
     │                    ▲
     └─ writes ansible/inventory.ini
                          │
 Ansible ─────────────────┤
   ├─ playbooks/app.yml    → Flask + gunicorn + systemd service (port 8080)
   └─ playbooks/nagios.yml → Nagios 4 + Apache + DropIt checks (port 80)
```

| Component | Details |
|---|---|
| App | Flask, SQLite for link metadata, gunicorn with 2 workers |
| Infrastructure | Terraform (AWS provider ~> 5.0), region `ap-south-1`, default `t3.small`, 20 GB root volume |
| Configuration | Ansible playbooks for the app and for Nagios |
| Monitoring | Nagios 4 checks: DropIt HTTP health, SSH availability, root disk usage, CPU load, logged-in users, process count |
| Network | Security group opens ports 22, 80 and 8080 to **your IP only** |

## Project structure

```
dropit/
├── app/
│   └── app.py                      # Flask application
├── terraform/
│   ├── main.tf                     # EC2, key pair, security group, inventory file
│   ├── variables.tf
│   ├── outputs.tf                  # prints the server's public IP
│   ├── inventory.tpl               # template for the Ansible inventory
│   └── terraform.tfvars.example    # copy to terraform.tfvars and fill in
├── ansible/
│   ├── ansible.cfg
│   ├── playbooks/
│   │   ├── app.yml                 # deploys DropIt
│   │   └── nagios.yml              # installs and configures Nagios
│   └── files/
│       ├── dropit.service          # systemd unit
│       └── dropit.cfg              # Nagios host and service definitions
├── docs/
└── screenshots/
```

## Prerequisites

- An AWS account with credentials configured locally (`aws configure`)
- [Terraform](https://developer.hashicorp.com/terraform/install)
- [Ansible](https://docs.ansible.com/ansible/latest/installation_guide/)
- An SSH key pair at `~/.ssh/id_ed25519` and `~/.ssh/id_ed25519.pub` (Terraform uploads the public key to AWS)
- An Ubuntu AMI ID for your chosen region

## Deployment

**1. Configure Terraform variables**

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars`:

```hcl
my_ip         = "YOUR_PUBLIC_IP/32"   # find it with: curl ifconfig.me
aws_region    = "ap-south-1"
instance_type = "t3.small"
ami_id        = "YOUR_UBUNTU_AMI_ID"
```

**2. Create the infrastructure**

```bash
terraform init
terraform plan
terraform apply
```

This creates the instance and writes `ansible/inventory.ini` with the server's IP. The server IP is also printed as the `server_ip` output.

**3. Deploy the app and monitoring**

```bash
cd ../ansible
ansible-playbook playbooks/app.yml
ansible-playbook playbooks/nagios.yml
```

**4. Open it**

| Service | URL |
|---|---|
| DropIt | `http://<server_ip>:8080` |
| Nagios | `http://<server_ip>/nagios4` |

Both are reachable only from the IP you put in `my_ip`. If your home IP changes, update `my_ip` and run `terraform apply` again.

**5. Tear down** (to avoid AWS charges)

```bash
cd terraform
terraform destroy
```

## Running locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install flask
DROPIT_UPLOAD_DIR=./uploads DROPIT_DATA_DIR=./data flask --app app/app.py run
```

Then open `http://127.0.0.1:5000`.

## Configuration

| Environment variable | Default | Purpose |
|---|---|---|
| `DROPIT_UPLOAD_DIR` | `/opt/dropit/uploads` | Where uploaded files are stored |
| `DROPIT_DATA_DIR` | `/opt/dropit/data` | Where the SQLite database lives |

## Security notes

- Terraform state, `terraform.tfvars` and the generated Ansible inventory contain account and network details, so they are excluded by `.gitignore` and never committed.
- Access to the server is restricted at the security-group level to a single IP address.
- Known limitations of this demo version:
  - No user authentication. The home page lists every active download link, so anyone who can reach the app can see them.
  - Traffic is plain HTTP (no TLS).
  - Uploaded files are not scanned for malware.

## Screenshots

<!-- Add screenshots to the screenshots/ folder, then uncomment and edit these lines:
![DropIt upload page](screenshots/dropit-home.png)
![Nagios service status](screenshots/nagios-services.png)
-->

## Possible improvements

- Add authentication or per-upload passwords
- Put the app behind HTTPS (nginx or an ALB with a certificate)
- Move Terraform state to a remote backend (S3 with locking)
- Add CI (lint and `terraform validate`) with GitHub Actions
