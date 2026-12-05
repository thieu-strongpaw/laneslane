#!/bin/bash

set -Eeuo pipefail
umask 077

# Configuration
APP_DIR="/srv/laneslane/app"
STATIC_DIR="/srv/laneslane/staticfiles"
DATA_DIR="/var/lib/laneslane"
CONFIG_DIR="/etc/laneslane"
BACKUP_DIR="/var/backups/laneslane"
APP_USER="laneslane"
SITE="laneslane"
DOMAIN="laneslane.strongpawcoding.com"
SETTINGS="laneslane.production"
PYTHON="$APP_DIR/.venv/bin/python"

# Helper functions
section() {
    echo
    echo "========================================"
    echo "$1"
    echo "========================================"
}

app() {
    sudo -u "$APP_USER" -H "$@"
}

django() {
    app "$PYTHON" manage.py "$@" --settings="$SETTINGS"
}

trap 'echo "Deployment failed at line $LINENO. Inspect the error before continuing." >&2' ERR

# Require root
if [[ $EUID -ne 0 ]]; then
    echo "Run with sudo."
    exit 1
fi

# Prevent simultaneous deployments
exec 9>/run/lock/laneslane-deploy.lock
flock -n 9 || {
    echo "Another deployment is running."
    exit 1
}

cd "$APP_DIR"

section "Checking Git repository"

if [[ "$(app git branch --show-current)" != "main" ]]; then
    echo "Production must be on main."
    exit 1
fi

STATUS=$(app git status --porcelain)

if [[ -n "$STATUS" ]]; then
    echo "Working tree is not clean."
    app git status
    exit 1
fi

section "Fetching updates"

app git fetch origin

OLD_COMMIT=$(app git rev-parse HEAD)
NEW_COMMIT=$(app git rev-parse origin/main)

echo "Current: $OLD_COMMIT"
echo "Target:  $NEW_COMMIT"

if ! app git merge-base --is-ancestor "$OLD_COMMIT" "$NEW_COMMIT"; then
    echo "Branches have diverged. Aborting."
    exit 1
fi

app git log --oneline HEAD.."$NEW_COMMIT"
app git diff --stat HEAD "$NEW_COMMIT"

read -r -p "Proceed with deployment? [y/N] " ANSWER

if [[ "$ANSWER" != "y" ]]; then
    exit 0
fi

section "Starting maintenance window"

apache2ctl configtest
a2dissite "$SITE"
apache2ctl configtest
systemctl reload apache2

read -r -p "Confirm existing requests and database writers have stopped [y/N] " ANSWER

if [[ "$ANSWER" != "y" ]]; then
    echo "Deployment stopped. Site remains disabled."
    exit 1
fi

section "Backing up production"

mkdir -p "$BACKUP_DIR"

BACKUP=$(mktemp -d \
    "$BACKUP_DIR/$(date +%Y%m%d-%H%M%S)-XXXXXX")

cp -a "$APP_DIR" "$BACKUP/app"
cp -a "$STATIC_DIR" "$BACKUP/staticfiles"
cp -a "$DATA_DIR" "$BACKUP/data"
cp -a "$CONFIG_DIR" "$BACKUP/config"

printf '%s\n' "$OLD_COMMIT" > "$BACKUP/commit.txt"

echo "Backup saved to: $BACKUP"

du -sh "$BACKUP"

section "Updating source code"

app git merge --ff-only "$NEW_COMMIT"

section "Installing dependencies"

app "$PYTHON" -m pip install -r requirements.txt
app "$PYTHON" -m pip check

section "Checking Django configuration"

django check
django makemigrations --check --dry-run

section "Reviewing database migrations"

django migrate --plan

read -r -p "Apply migrations? [y/N] " ANSWER

if [[ "$ANSWER" != "y" ]]; then
    echo "Deployment stopped. Site remains disabled."
    exit 1
fi

section "Applying database migrations"

django migrate --noinput

section "Collecting static files"

django collectstatic --noinput

section "Production security checks"

django check --deploy

section "Bringing website online"

a2ensite "$SITE"
apache2ctl configtest
systemctl reload apache2

section "Testing website"

curl --fail --silent --show-error \
    --max-time 20 \
    -o /dev/null \
    -w 'Local HTTP status: %{http_code}\n' \
    -H "Host: $DOMAIN" \
    http://127.0.0.1:8080/

curl --fail --silent --show-error \
    --max-time 20 \
    -o /dev/null \
    -w 'Public HTTP status: %{http_code}\n' \
    "https://$DOMAIN/"

section "Deployment complete"

echo "Previous commit: $OLD_COMMIT"
echo "Deployed commit: $(app git rev-parse HEAD)"
echo "Backup: $BACKUP"
