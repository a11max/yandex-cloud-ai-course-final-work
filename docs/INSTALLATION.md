# Установка на виртуальную машину

## 1. Требования

Рекомендуемая стартовая конфигурация ВМ для небольшого коллектива:

- Linux x86-64 (например, Ubuntu Server 22.04/24.04 LTS);
- 2 vCPU;
- 4 ГБ RAM;
- 20 ГБ диска для ОС, контейнера, SQLite и журнала;
- сетевой доступ к `ai.api.cloud.yandex.net`;
- Docker Engine и Docker Compose Plugin;
- доменное имя и HTTPS-сертификат для внешнего доступа.

Это стартовая оценка, а не измеренный минимум: фактическая нагрузка зависит от количества одновременно работающих пользователей и объёма локальной истории.

## 2. Получение проекта

Распакуйте архив в каталог, например `/opt/rag_web_assistant`, и перейдите в него:

```bash
cd /opt/rag_web_assistant
```

## 3. Настройка Yandex AI Studio

Создайте `.env`:

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Заполните:

```ini
folder_id=ВАШ_FOLDER_ID
api_key=ВАШ_API_KEY
VECTOR_STORE_ID=
```

`folder_id` и `api_key` сохранены под теми же именами, что использовались в ноутбуке. Можно использовать и альтернативные имена `YANDEX_FOLDER_ID` и `YANDEX_API_KEY`.

Не добавляйте `.env` в Git и не копируйте его в общедоступные каталоги.

## 4. Сборка и запуск

```bash
./install.sh
```

При первом запуске скрипт создаёт `.env`, если его ещё нет. При повторном запуске проверяет Docker, генерирует `APP_SECRET_KEY`, собирает образ и поднимает контейнер.

Проверка состояния:

```bash
docker compose ps
docker compose logs -f rag-app
curl http://127.0.0.1:8000/health
```

Ожидаемый ответ health-check: `{"status":"ok","service":"rag-web-assistant"}`.

## 5. Создание Vector Store

Создайте один индекс:

```bash
docker compose exec rag-app python scripts/create_vector_store.py --no-save
```

Скопируйте выведенный ID в `.env` на хостовой машине:

```ini
VECTOR_STORE_ID=ИЗВЛЕЧЕННЫЙ_ID
```

Перезапустите приложение, чтобы оно прочитало переменную:

```bash
docker compose up -d
```

Скрипт по умолчанию использует имя `rag_knowledge_base`. Новый Vector Store не создаётся автоматически при запуске приложения, чтобы случайно не плодить индексы.

## 6. Наполнение базы знаний

Поместите PDF и TXT для общей базы знаний в каталог `data/` на хосте. Файл расписания `data/14-расписание осень 2026.xlsx` и каталог `data/labs/` используются локальными инструментами и не отправляются в Vector Store:

```bash
cp /путь/к/документам/*.pdf data/
```

Запустите импорт:

```bash
docker compose exec rag-app python scripts/ingest_folder.py --dir data
```

Скрипт пропускает документы с уже встречавшимся SHA-256. При рекурсивном импорте каталог лабораторных `data/labs/` исключается автоматически. Excel-расписание не загружается в Vector Store. Чтобы принудительно загрузить повторно:

```bash
docker compose exec rag-app python scripts/ingest_folder.py --dir data --force
```

Проверка статусов индекса:

```bash
docker compose exec rag-app python scripts/check_index.py --watch
```

Проверка RAG:

```bash
docker compose exec rag-app python scripts/test_rag.py "Что говорится в документах о ...?"
```

## 7. Импорт пользователей

См. `USERS.md`. CSV-файл должен быть в каталоге `examples/` или другом доступном контейнеру пути.

## 8. HTTPS и Nginx

Compose публикует FastAPI только на `127.0.0.1:8000`. Для внешнего доступа настройте Nginx на хосте и TLS-сертификат.

1. Установите Nginx и Certbot средствами вашего дистрибутива.
2. Скопируйте `deploy/nginx.conf.example` в `/etc/nginx/sites-available/rag-web-assistant`.
3. Замените `rag.example.ru` и пути к TLS-сертификату.
4. Получите сертификат Certbot и активируйте конфигурацию Nginx.
5. Проверьте `nginx -t`, затем перезагрузите Nginx.
6. Убедитесь, что `APP_SECURE_COOKIES=true` в `.env`.

Не открывайте порт `8000` в публичном firewall. Для Nginx с TLS должны быть доступны порты 80/443, а 8000 — только локально.

Приложение требует HTTPS в production, потому что сессионная cookie имеет флаг `Secure`.

## 9. Обновление

```bash
./update.sh
```

Перед обновлением сделайте резервную копию SQLite.

## 10. Остановка и перезапуск

```bash
docker compose stop
docker compose start
# или
 docker compose down
```

`docker compose down` не удаляет каталоги `storage/` и `data/`.

## 11. Резервное копирование

```bash
docker compose exec rag-app python scripts/backup.py
```

Копии создаются в `storage/backups/`. Переносите их на отдельный защищённый носитель. Резервная копия не включает `.env` и секреты.

## 12. Где находятся данные

- `storage/rag_app.db` — SQLite с пользователями и диалогами;
- `storage/ingestion_manifest.json` — локальный журнал загруженных файлов;
- `storage/credentials_*.csv` — временные пароли после импорта (удалить после передачи);
- `data/` — локальные исходники для загрузки в Vector Store;
- Vector Store и загруженные облачные файлы — в Yandex AI Studio.

## Обновление с версии 1.0.1

Перед заменой файлов остановите контейнер и сделайте резервную копию `.env` и `storage/`. Распакуйте новую версию поверх каталога проекта, сохранив прежний `.env` и содержимое `storage/`. В Windows при распаковке ZIP выберите замену существующих файлов; файл `.env` из архива не поставляется, поэтому ваш действующий `.env` останется на месте. В старом `.env` рекомендуется установить `MAX_OUTPUT_TOKENS=4096` и `FILE_SEARCH_MAX_RESULTS=10`. Системная инструкция из `prompts/system_prompt.txt` имеет приоритет над старым параметром `ASSISTANT_INSTRUCTIONS`. Затем выполните `docker compose up -d --build`. Повторно создавать Vector Store и импортировать пользователей не требуется.
