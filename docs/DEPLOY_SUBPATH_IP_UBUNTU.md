# Развёртывание на Ubuntu 24.04 по адресу https://158.160.175.155/rag_web_assistant/

Эта версия приложения поддерживает вложенный путь через `APP_BASE_PATH`. Nginx удаляет префикс URL перед передачей FastAPI, а HTML, API, статические файлы, перенаправления и cookie остаются в пространстве `/rag_web_assistant/`.

## 1. Подготовить виртуальную машину

Убедитесь в панели облачного провайдера, что к сетевой группе ВМ разрешён входящий TCP на порты 22 (SSH — ограничить вашим IP), 80 и 443. Входящий порт 8000 открывать не нужно. Убедитесь, что `158.160.175.155` — закреплённый публичный IP этой ВМ.

Подключитесь:

```bash
ssh <SSH_USER>@158.160.175.155
```

Обновите Ubuntu и установите утилиты:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y ca-certificates curl gnupg unzip nginx ufw
```

## 2. Установить Docker Engine и Compose Plugin

Используется официальный apt-репозиторий Docker (Ubuntu Noble 24.04):

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run hello-world
sudo docker compose version
```

Если вы хотите выполнять Docker без `sudo`, добавьте своего пользователя в группу Docker и заново войдите по SSH:

```bash
sudo usermod -aG docker $USER
```

Участник группы `docker` фактически получает привилегии root. Для более строгой модели безопасности оставьте использование `sudo docker ...`. Скрипт `install.sh` ожидает команду `docker` без `sudo`; поэтому либо используйте группу Docker, либо запускайте установку от root после осознанной проверки владельца файлов.

## 3. Передать архив на сервер

На своём Windows-компьютере из PowerShell, в каталоге с архивом 1.1.1:

```powershell
scp .\rag_web_assistant_1.1.1.zip <SSH_USER>@158.160.175.155:/tmp/
```

На сервере:

```bash
sudo mkdir -p /opt
sudo unzip /tmp/rag_web_assistant_1.1.1.zip -d /opt
sudo chown -R $USER:$USER /opt/rag_web_assistant
cd /opt/rag_web_assistant
```

## 4. Настроить `.env`

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Заполните как минимум:

```ini
folder_id=ВАШ_YANDEX_FOLDER_ID
api_key=ВАШ_YANDEX_API_KEY
VECTOR_STORE_ID=ВАШ_СУЩЕСТВУЮЩИЙ_VECTOR_STORE_ID
APP_NAME=Максименко А.Н.
APP_ENV=production
APP_BASE_PATH=/rag_web_assistant
APP_TIMEZONE=Europe/Moscow
APP_SECURE_COOKIES=true
APP_SECRET_KEY=СЛУЧАЙНАЯ_СТРОКА_НЕ_КОРОЧЕ_32_СИМВОЛОВ
ASSISTANT_PROMPT_FILE=/app/prompts/system_prompt.txt
```

Сгенерировать секрет можно командой `openssl rand -hex 32`, а затем вставить результат в `APP_SECRET_KEY`. `VECTOR_STORE_ID` — используйте тот же индекс Yandex AI Studio, что применялся в локальной версии, если хотите сохранить существующую базу знаний. Не создавайте новый Vector Store без необходимости.

В `docker-compose.yml` порт уже привязан к `127.0.0.1:8000`, поэтому снаружи контейнер доступен только через Nginx. Проверьте это: `docker compose config`.

## 5. Запустить приложение

```bash
mkdir -p storage data examples
chmod 700 storage
./install.sh
docker compose ps
curl http://127.0.0.1:8000/health
```

Приложение должно отвечать `status: ok`. Если `install.sh` сообщает, что Docker не найден или нет прав, проверьте `docker --version`, `docker compose version` и доступ пользователя к Docker.

## 6. Проверить конфигурацию сети и UFW

Для UFW разрешите SSH и Nginx; затем включите firewall:

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
sudo ufw status
```

Важно: отдельно откройте TCP 80 и 443 во внешней сетевой группе/правилах firewall облачного провайдера. Порт 8000 наружу не публикуйте. Docker предупреждает, что опубликованные на внешние интерфейсы порты контейнеров могут обходить правила UFW; в данном compose публикация ограничена loopback `127.0.0.1`.

## 7. Установить Nginx и включить временный HTTP-конфиг

Создайте каталог challenge и скопируйте bootstrap-конфигурацию:

```bash
sudo mkdir -p /var/www/certbot/.well-known/acme-challenge
sudo cp deploy/nginx-ip-bootstrap.conf.example /etc/nginx/sites-available/rag_web_assistant
sudo ln -sfn /etc/nginx/sites-available/rag_web_assistant /etc/nginx/sites-enabled/rag_web_assistant
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

Если включён стандартный сайт Nginx и он перехватывает IP, отключите его: `sudo rm -f /etc/nginx/sites-enabled/default`, затем `sudo nginx -t && sudo systemctl reload nginx`.

Проверьте извне, что порт 80 доступен. Пока это только этап выпуска сертификата; не используйте HTTP для ввода реальных паролей.

## 8. Выпустить HTTPS-сертификат непосредственно для IP

На дату подготовки этой инструкции Let's Encrypt выдаёт IP-сертификаты по краткосрочному профилю `shortlived`; срок действия около 160 часов. Для webroot-метода нужен Certbot версии 5.4 или новее. Официальное описание: https://letsencrypt.org/2026/03/11/shorter-certs-certbot/

Установите Certbot из Snap и проверьте версию:

```bash
sudo snap install --classic certbot
sudo ln -sfn /snap/bin/certbot /usr/local/bin/certbot
certbot --version
```

Убедитесь, что версия не ниже 5.4. Затем запросите сертификат (укажите свой рабочий e-mail вместо `admin@example.com`):

```bash
sudo certbot certonly \
  --webroot --webroot-path /var/www/certbot \
  --ip-address 158.160.175.155 \
  --preferred-profile shortlived \
  --cert-name 158.160.175.155 \
  --agree-tos -m admin@example.com
```

Если выпуск успешен, проверьте реальные пути:

```bash
sudo certbot certificates
```

Если Certbot создал каталог с другим именем, поправьте пути `ssl_certificate` и `ssl_certificate_key` в следующем конфиге соответственно.

## 9. Включить окончательный HTTPS-конфиг Nginx

```bash
sudo cp deploy/nginx-ip-https.conf.example /etc/nginx/sites-available/rag_web_assistant
sudo nginx -t
sudo systemctl reload nginx
```

Проверьте, что пути сертификатов совпадают с выводом `certbot certificates`. Nginx слушает 80 только для challenge и перенаправления, 443 обслуживает веб-приложение.

## 10. Настроить автообновление короткоживущего IP-сертификата

Проверьте, что таймер Certbot установлен и активен:

```bash
systemctl list-timers --all | grep -i certbot
```

Certbot обычно ставит автоматическое периодическое обновление вместе со Snap. Добавьте deploy-hook, чтобы Nginx перечитывал сертификат после каждого успешного обновления:

```bash
sudo install -d -m 755 /etc/letsencrypt/renewal-hooks/deploy
sudo tee /etc/letsencrypt/renewal-hooks/deploy/reload-nginx >/dev/null <<'EOF'
#!/bin/sh
systemctl reload nginx
EOF
sudo chmod 755 /etc/letsencrypt/renewal-hooks/deploy/reload-nginx
```

Проверьте автоматизацию тестовым обновлением, если поддерживается вашим Certbot/ACME профилем:

```bash
sudo certbot renew --dry-run
```

IP-сертификаты очень короткоживущие, поэтому не отключайте timer и контролируйте результат обновлений. Если таймера нет, настройте systemd timer/cron по документации Certbot.

## 11. Проверить приложение

Откройте в браузере:

`https://158.160.175.155/rag_web_assistant/`

Адрес без завершающего слеша должен перенаправляться на вариант со слешем. Проверьте вход, первоначальную смену пароля, загрузку списка чатов, отправку вопроса и выход. Статика и API должны обращаться к тому же префиксу `/rag_web_assistant/`.

Для локальной диагностики на сервере:

```bash
curl -sS http://127.0.0.1:8000/health
docker compose ps
docker compose logs --tail=100 rag-app
sudo nginx -t
sudo journalctl -u nginx -n 100 --no-pager
```

## 12. Перенос локальных пользователей и истории (необязательно)

Если хотите перенести локальную базу с Windows, остановите локальный контейнер, скопируйте файл `storage/rag_app.db` и, если он есть, `storage/ingestion_manifest.json` на сервер в `/opt/rag_web_assistant/storage/`. Не переносите временные CSV с открытыми паролями без необходимости; не пересоздавайте пользователей, если импортируете готовую базу. Перед заменой сделайте резервную копию серверной базы.

Vector Store находится в Yandex AI Studio, поэтому при использовании прежнего `folder_id`, `api_key` и `VECTOR_STORE_ID` повторно загружать документы не нужно. Локальная папка `data/` нужна для дальнейшего добавления новых файлов и ведения манифеста.

## 13. Обновление и резервное копирование

Перед обновлением/изменениями:

```bash
cd /opt/rag_web_assistant
docker compose exec rag-app python scripts/backup.py
cp .env .env.backup
```

Не выполняйте `docker compose down -v` и не удаляйте `storage/`. SQLite, журнал индексации и локальные файлы хранятся на хосте в каталогах `storage/` и `data/`.
