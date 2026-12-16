# BloodBridge — AWS Blood Bank Management Platform

BloodBridge is a centralized web-based blood bank management system connecting **Administrators**, **Blood Donors**, and **Recipients** using **Flask (Python)** on **Amazon EC2**, an **Nginx HTTPS Gateway**, **Amazon DynamoDB**, **AWS IAM Roles**, and optional **Amazon SNS** emergency alerts.

---

## Architecture Overview

```mermaid
flowchart LR
    U["Users (Admin / Donor / Recipient)"] -->|HTTPS 443| NGX["Nginx HTTPS Gateway (EC2)"]
    NGX -->|HTTP 127.0.0.1:5000| GUN["Flask + Gunicorn (EC2)"]
    GUN -->|IAM Instance Profile| IAM["IAM Role (BloodBridgeEC2Role)"]
    IAM -->|Least-Privilege SDK| DDB[("Amazon DynamoDB (5 Tables)")]
    IAM -->|Emergency Broadcast| SNS["Amazon SNS Topic"]
```

### AWS Services Used
| Service | Purpose |
| :--- | :--- |
| **Amazon EC2** | Hosts the Python/Flask + Gunicorn application server and Nginx reverse proxy |
| **Nginx HTTPS Gateway** | Terminates TLS (HTTPS on port 443), redirects HTTP to HTTPS, enforces security headers |
| **Amazon DynamoDB** | Serverless NoSQL storage for users, blood inventory, blood requests, donor schedules, and notifications |
| **AWS IAM** | `BloodBridgeEC2Role` instance profile grants EC2 least-privilege DynamoDB & SNS access without static credentials |
| **Amazon SNS** *(optional)* | Broadcasts emergency blood request notifications to subscribed hospital/donor endpoints |

---

## Project Structure

```text
BloodBridge-AWS Project/
├── app/
│   ├── __init__.py                 # Flask app factory + ProxyFix for Nginx HTTPS
│   ├── config.py                   # Environment-based AWS & app config
│   ├── aws_clients.py              # boto3 DynamoDB & SNS clients (uses EC2 IAM Role)
│   ├── models/
│   │   └── db.py                   # DynamoDBStore + InMemoryStore (offline dev/test)
│   ├── services/
│   │   └── notifications.py        # Emergency request & low-stock alert service
│   ├── routes/
│   │   ├── auth.py                 # Registration, Login, Logout
│   │   ├── main.py                 # Public live inventory, /dashboard router, /health
│   │   ├── admin.py                # Admin inventory, request fulfillment, schedule & alert management
│   │   ├── donor.py                # Donor scheduling, availability toggle, matching emergency alerts
│   │   ├── recipient.py            # Blood request submission (normal/emergency)
│   │   └── api.py                  # JSON endpoints (/api/inventory, /api/alerts)
│   ├── templates/                  # HTML5 templates for all roles
│   └── static/                     # CSS & JS assets
├── deploy/
│   ├── nginx/bloodbridge.conf      # Nginx HTTPS reverse proxy configuration
│   └── systemd/bloodbridge.service # Gunicorn systemd service unit
├── infra/
│   ├── cloudformation-bloodbridge.yaml # Full AWS stack (EC2, DynamoDB, IAM, SG, SNS)
│   └── iam-policy-dynamodb.json        # Standalone least-privilege IAM policy
├── scripts/
│   ├── init_db.py                  # Creates DynamoDB tables & seeds inventory + admin
│   └── ec2_deploy.sh               # EC2 deployment script (venv, Nginx TLS, systemd)
├── tests/
│   └── test_app.py                 # Automated pytest suite
├── requirements.txt
├── .env.example
└── wsgi.py
```

---

## DynamoDB Data Model

1. **`BloodBridge_Users`** — PK: `user_id` | GSIs: `email-index` (`email`), `role-index` (`role`)
2. **`BloodBridge_Inventory`** — PK: `blood_group` (`A+`, `A-`, `B+`, `B-`, `AB+`, `AB-`, `O+`, `O-`)
3. **`BloodBridge_Requests`** — PK: `request_id` | GSIs: `recipient-index` (`recipient_id`), `status-index` (`status`)
4. **`BloodBridge_Schedules`** — PK: `schedule_id` | GSI: `donor-index` (`donor_id`)
5. **`BloodBridge_Notifications`** — PK: `notification_id`

---

## Quick Start (Local Development & Testing)

For offline local development without an AWS account, run with the persistent **SQLite** database (`STORAGE_BACKEND=sqlite`, saved to `instance/bloodbridge.db`), `STORAGE_BACKEND=memory` for unit tests, or DynamoDB Local (`DYNAMODB_ENDPOINT_URL=http://localhost:8000`).

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# Run automated tests
pytest -v

# Run locally with persistent SQLite database (instance/bloodbridge.db) & LAN access
python scripts/run_local.py
```

---

## Deploying to AWS (EC2 + Nginx HTTPS + DynamoDB + IAM)

### Option 1: Deploy Infrastructure with AWS CloudFormation
1. Deploy `infra/cloudformation-bloodbridge.yaml` via the AWS CloudFormation Console or AWS CLI:
   ```bash
   aws cloudformation deploy \
     --template-file infra/cloudformation-bloodbridge.yaml \
     --stack-name bloodbridge-prod \
     --capabilities CAPABILITY_NAMED_IAM \
     --parameter-overrides KeyName=<your-ec2-keypair> AllowedSshCidr=<your-ip>/32
   ```
2. Copy the project repository onto the created EC2 instance and run:
   ```bash
   bash scripts/ec2_deploy.sh
   ```
3. Visit `https://<EC2-Public-IP>` (or attach your domain + Let's Encrypt TLS certificate via `certbot --nginx`).

### Option 2: Manual AWS Console Setup
1. **IAM Role**: Create an IAM Role for EC2 (`BloodBridgeEC2Role`) and attach `infra/iam-policy-dynamodb.json`.
2. **EC2 Instance**: Launch an Amazon Linux 2023 instance with ports `80`, `443`, and `22` allowed in its Security Group, and attach `BloodBridgeEC2Role` as its Instance Profile.
3. **Bootstrap**: SSH into EC2, clone this project, and run `bash scripts/ec2_deploy.sh` — it creates the 5 DynamoDB tables via `scripts/init_db.py`, configures Nginx HTTPS, and starts Gunicorn under `systemd`.

---

## Default Seeded Admin Credentials (Change Immediately in Production)
When running `scripts/init_db.py`, an administrator account is created from `.env`:
- **Email**: `ADMIN_EMAIL` (default: `admin@bloodbridge.org`)
- **Password**: `ADMIN_PASSWORD` (default: `ChangeMe123!`)
