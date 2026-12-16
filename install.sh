#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker не найден. Установите Docker Engine и Docker Compose Plugin: https://docs.docker.com/engine/install/"
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Не найден Docker Compose Plugin (команда docker compose)."
  exit 1
fi
if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
  echo "Создан .env из .env.example. Заполните folder_id и api_key, затем повторите ./install.sh"
  exit 0
fi

python3 - <<'PY'
from pathlib import Path
import secrets
p = Path('.env')
s = p.read_text(encoding='utf-8')
placeholder = 'APP_SECRET_KEY=REPLACE_WITH_RANDOM_SECRET_AT_LEAST_32_CHARS'
if placeholder in s:
    s = s.replace(placeholder, 'APP_SECRET_KEY=' + secrets.token_urlsafe(48))
    p.write_text(s, encoding='utf-8')
p.chmod(0o600)
PY

if grep -Eq '^(folder_id|YANDEX_FOLDER_ID)=YOUR_|^(api_key|YANDEX_API_KEY)=YOUR_' .env; then
  echo "Заполните folder_id и api_key в .env перед установкой."
  exit 1
fi
mkdir -p storage data examples
if [[ "$(uname -s)" == "Linux" ]]; then
  chown -R 10001:10001 storage 2>/dev/null || true
fi
chmod 700 storage

echo "Сборка и запуск контейнера..."
docker compose up -d --build
echo
echo "Приложение запущено на 127.0.0.1:8000. Не публикуйте этот порт напрямую в интернет."
echo "Настройте HTTPS reverse proxy по примеру docs/nginx.conf.example."
echo "Проверка: docker compose ps"
