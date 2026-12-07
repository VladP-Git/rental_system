#!/bin/bash
set -e

LOG_FILE="/home/ec2-user/server_init.log"
exec > >(tee -a "$LOG_FILE") 2>&1

APP_DIR="/home/ec2-user/rental_system"
REPO_URL="https://github.com/VladP-Git/rental_system"
PRIVATE_REPO_PATH="github.com/VladP-Git/rental_system_private"
DNS_DIR="/home/ec2-user/scripts/dns"

echo "=== 1. Настройка Swap (2 ГБ) для стабильной работы на t3.micro ==="
if [ ! -f /swapfile ]; then
    sudo dd if=/dev/zero of=/swapfile bs=128M count=16
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
    sudo swapon /swapfile
    echo '/swapfile swap swap defaults 0 0' | sudo tee -a /etc/fstab
fi

echo "=== 2. Установка Docker, Compose, Buildx, Git, Cron и bind-utils ==="
sudo dnf update -y
sudo dnf install -y docker cronie git bind-utils
sudo systemctl enable --now docker
sudo systemctl enable --now crond
sudo usermod -aG docker ec2-user

ARCH=$(uname -m)
if [ "$ARCH" = "x86_64" ]; then
    BUILDX_ARCH="amd64"
    DOCKER_COMPOSE_ARCH="x86_64"
else
    BUILDX_ARCH="arm64"
    DOCKER_COMPOSE_ARCH="aarch64"
fi

DOCKER_CLI_PLUGINS_DIR="/usr/libexec/docker/cli-plugins"
sudo mkdir -p "$DOCKER_CLI_PLUGINS_DIR"



sudo curl -SL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$DOCKER_COMPOSE_ARCH" \
    -o "$DOCKER_CLI_PLUGINS_DIR/docker-compose"
sudo chmod +x "$DOCKER_CLI_PLUGINS_DIR/docker-compose"

sudo curl -SL "https://github.com/docker/buildx/releases/download/v0.37.1/buildx-v0.37.1.linux-$BUILDX_ARCH" \
    -o "$DOCKER_CLI_PLUGINS_DIR/docker-buildx"
sudo chmod +x "$DOCKER_CLI_PLUGINS_DIR/docker-buildx"



sudo systemctl restart docker

echo "=== 3. Настройка часового пояса Europe/Berlin ==="
sudo timedatectl set-timezone Europe/Berlin

echo "=== 4. Клонирование репозитория в $APP_DIR и загрузка .env ==="
if [ ! -d "$APP_DIR" ]; then
    git clone "$REPO_URL" "$APP_DIR"
    sudo chown -R ec2-user:ec2-user "$APP_DIR"
fi

if [ -n "$GITHUB_PRIVATE_TOKEN" ] && [ ! -f "$APP_DIR/.env" ]; then
    echo "Загрузка .env из приватного репозитория..."
    TMP_PRIV_DIR="/tmp/rental_system_private"
    rm -rf "$TMP_PRIV_DIR"
    git clone --depth 1 "https://x-access-token:${GITHUB_PRIVATE_TOKEN}@${PRIVATE_REPO_PATH}" "$TMP_PRIV_DIR"
    cp "$TMP_PRIV_DIR/.env" "$APP_DIR/.env"
    rm -rf "$TMP_PRIV_DIR"
    sudo chown ec2-user:ec2-user "$APP_DIR/.env"
    chmod 600 "$APP_DIR/.env"
    echo "Файл .env успешно установлен."
else
    echo "GITHUB_PRIVATE_TOKEN не задан или .env уже существует — пропускаем автозагрузку."
fi

echo "=== 5. Настройка скрипта и Cron для deSEC DDNS ==="
mkdir -p "$DNS_DIR"

cat << 'EOF' > "$DNS_DIR/dedyn_update_ip.sh"
#!/bin/bash
ENV_FILE="/home/ec2-user/rental_system/.env"
LOG="/home/ec2-user/scripts/dns/dedyn_check_new_ip.log"

if [ ! -f "$ENV_FILE" ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') — Ожидание файла $ENV_FILE..." >> "$LOG"
    exit 0
fi

DESEC_DOMAIN=$(grep -E '^DESEC_DOMAIN=' "$ENV_FILE" | cut -d '=' -f2- | tr -d '\r"')
DESEC_TOKEN=$(grep -E '^DESEC_TOKEN=' "$ENV_FILE" | cut -d '=' -f2- | tr -d '\r"')

if [ -z "$DESEC_DOMAIN" ] || [ -z "$DESEC_TOKEN" ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') — DESEC_DOMAIN или DESEC_TOKEN не заданы в .env" >> "$LOG"
    exit 0
fi

echo "$(date '+%Y-%m-%d %H:%M:%S') — запуск скрипта - актуализация IP в deSEC" >> "$LOG" 2>&1
curl -s "https://update.dedyn.io" --user "${DESEC_DOMAIN}:${DESEC_TOKEN}" >> "$LOG" 2>&1
printf ' <<< - РЕЗУЛЬТАТ <<<\n' >> "$LOG"
printf 'Актуальные данные:\n' >> "$LOG"
nslookup "${DESEC_DOMAIN}" >> "$LOG" 2>&1
printf '%s\n' '----------------------------------------' >> "$LOG"
EOF

chmod +x "$DNS_DIR/dedyn_update_ip.sh"
sudo chown -R ec2-user:ec2-user "$DNS_DIR"

# Первый запуск привязки IP сразу при старте инстанса
sudo -u ec2-user "$DNS_DIR/dedyn_update_ip.sh"

CRON_JOB="*/5 * * * * $DNS_DIR/dedyn_update_ip.sh"
(sudo -u ec2-user crontab -l 2>/dev/null | grep -v "dedyn_update_ip.sh" || true; echo "$CRON_JOB") | sudo -u ec2-user crontab -
crontab -l
sudo systemctl status crond
echo "=== 6. Автозапуск контейнеров, если .env на месте ==="
if [ -f "$APP_DIR/.env" ]; then
    cd "$APP_DIR"
    sudo -u ec2-user docker compose up -d --build
fi

echo "=== Инициализация EC2 завершена! ==="
