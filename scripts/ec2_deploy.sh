#!/bin/bash
# Deploy BloodBridge Flask + Gunicorn + Nginx HTTPS Gateway on Amazon EC2 (Amazon Linux 2023)
set -euo pipefail

APP_DIR="/opt/bloodbridge"
REPO_SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Copying application files to ${APP_DIR}"
sudo mkdir -p "${APP_DIR}"
sudo cp -r "${REPO_SRC}/app" "${REPO_SRC}/scripts" "${REPO_SRC}/wsgi.py" "${REPO_SRC}/requirements.txt" "${APP_DIR}/"
sudo chown -R ec2-user:ec2-user "${APP_DIR}"

echo "==> Creating Python virtual environment and installing dependencies"
python3 -m venv "${APP_DIR}/.venv"
"${APP_DIR}/.venv/bin/pip" install --upgrade pip
"${APP_DIR}/.venv/bin/pip" install -r "${APP_DIR}/requirements.txt"

if [ ! -f "${APP_DIR}/.env" ]; then
  echo "==> Creating default .env from .env.example (edit SECRET_KEY and region as needed)"
  cp "${REPO_SRC}/.env.example" "${APP_DIR}/.env"
fi

echo "==> Initializing DynamoDB tables and seeding inventory + admin account"
set -a
source "${APP_DIR}/.env"
set +a
"${APP_DIR}/.venv/bin/python" "${APP_DIR}/scripts/init_db.py"

echo "==> Configuring Nginx HTTPS reverse proxy"
sudo mkdir -p /etc/nginx/ssl
if [ ! -f /etc/nginx/ssl/bloodbridge.crt ]; then
  sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    -keyout /etc/nginx/ssl/bloodbridge.key \
    -out /etc/nginx/ssl/bloodbridge.crt \
    -subj "/CN=bloodbridge.local"
fi
sudo cp "${REPO_SRC}/deploy/nginx/bloodbridge.conf" /etc/nginx/conf.d/bloodbridge.conf
sudo rm -f /etc/nginx/conf.d/default.conf || true
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl restart nginx

echo "==> Installing and starting Gunicorn systemd service"
sudo cp "${REPO_SRC}/deploy/systemd/bloodbridge.service" /etc/systemd/system/bloodbridge.service
sudo systemctl daemon-reload
sudo systemctl enable bloodbridge
sudo systemctl restart bloodbridge

echo "==> Deployment complete! Verify with: curl -k https://localhost/health"
