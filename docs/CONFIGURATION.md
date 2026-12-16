# Конфигурация

Все параметры задаются в `.env`. После изменения перезапустите контейнер: `docker compose up -d`.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `folder_id` / `YANDEX_FOLDER_ID` | — | Каталог Yandex Cloud |
| `api_key` / `YANDEX_API_KEY` | — | API-ключ сервисного аккаунта |
| `VECTOR_STORE_ID` | — | ID единственного используемого Vector Store |
| `YANDEX_BASE_URL` | `https://ai.api.cloud.yandex.net/v1` | API endpoint |
| `YANDEX_MODEL` | `deepseek-v4.1-flash` | Имя модели либо полный `gpt://...` URI |
| `ASSISTANT_PROMPT_FILE` | `/app/prompts/system_prompt.txt` | Путь к редактируемому системному промпту. Файл имеет приоритет над устаревшим `ASSISTANT_INSTRUCTIONS` |
| `ASSISTANT_INSTRUCTIONS` | — | Устаревший резервный способ задания промпта, если файл не найден |
| `MAX_OUTPUT_TOKENS` | `4096` | Верхний лимит генерации; увеличен для полных табличных ответов |
| `MAX_INPUT_CHARACTERS` | `10000` | Максимальная длина одного вопроса |
| `FILE_SEARCH_MAX_RESULTS` | `10` | Сколько фрагментов File Search может вернуть |
| `SCHEDULE_FILE` | `data/14-расписание осень 2026.xlsx` | Excel-файл для локального инструмента расписания |
| `LABS_DIR` | `data/labs` | Каталог студенческих лабораторных работ (`.txt`, `.py`, `.md`) |
| `ENABLE_WEB_SEARCH` | `true` | Разрешить модели выбирать встроенный Web Search |
| `WEB_SEARCH_CONTEXT_SIZE` | `medium` | Контекст веб-поиска: `low`, `medium` или `high` |
| `AGENT_MAX_TOOL_ROUNDS` | `5` | Максимум последовательных раундов локальных Function Calling |
| `REASONING_EFFORT` | пусто | Необязательная глубина reasoning; задавать только для совместимой модели (`minimal`, `low`, `medium`, `high`, `xhigh`) |
| `APP_TIMEZONE` | `Europe/Moscow` | Часовой пояс для границ дневных/месячных квот |
| `APP_SECRET_KEY` | генерируется install.sh | Секрет для HMAC-хеширования сессионных токенов |
| `APP_SECURE_COOKIES` | `true` в production | Требовать HTTPS для сессионной cookie |
| `SESSION_IDLE_MINUTES` | `60` | Таймаут бездействия |
| `SESSION_ABSOLUTE_HOURS` | `12` | Абсолютный срок сессии |
| `MAX_LOGIN_ATTEMPTS` | `5` | Неудачные попытки входа |
| `LOGIN_WINDOW_MINUTES` | `15` | Окно подсчёта ошибок входа |
| `DEFAULT_DAILY_LIMIT` | `30` | Суточная квота для новых пользователей |
| `DEFAULT_MONTHLY_LIMIT` | `500` | Месячная квота для новых пользователей |
| `RATE_LIMIT_PER_MINUTE` | `5` | Максимум запросов за минуту на пользователя |
| `RATE_LIMIT_PER_HOUR` | `30` | Максимум запросов за час на пользователя |
| `MAX_CONCURRENT_REQUESTS` | `1` | Параллельные запросы одного пользователя |
| `GLOBAL_MONTHLY_REQUEST_LIMIT` | `0` | Общий лимит запросов; 0 — отключено |
| `GLOBAL_MONTHLY_TOKEN_LIMIT` | `0` | Общий лимит токенов; 0 — отключено |
| `CHUNK_SIZE_TOKENS` | `800` | Размер чанка при индексации |
| `CHUNK_OVERLAP_TOKENS` | `100` | Перекрытие чанков |
| `INGESTION_WAIT_SECONDS` | `240` | Время ожидания завершения индексации |
| `MAX_UPLOAD_BYTES` | `31457280` | Максимальный размер файла для CLI |
| `DATABASE_PATH` | `/app/storage/rag_app.db` | Путь к SQLite |

В `.env.example` намеренно оставлены placeholders для API-ключа и folder ID. Секреты нужно указать перед запуском.

## Системный промпт

Основная инструкция хранится в `prompts/system_prompt.txt`. Каталог монтируется в контейнер как `/app/prompts:ro`, поэтому файл можно редактировать на хосте без пересборки Docker-образа. После изменения выполните `docker compose restart rag-app`.

Инструкция универсальна для научных, учебных и иных документов; отдельно описывает сохранение строк, групп, периодичности и других полей структурированных данных. При необходимости можно указать другой файл через `ASSISTANT_PROMPT_FILE`.

## Локальные инструменты

`SCHEDULE_FILE` читается через `openpyxl` напрямую, без помещения Excel-файла в Vector Store. `LABS_DIR` содержит исходники лабораторных, которые читаются отдельными безопасными функциями; Python-код из них не исполняется. При рекурсивной массовой индексации PDF/TXT каталог `LABS_DIR` исключается, чтобы не создавать дубли и не отправлять студенческий код в общий Vector Store.

Web Search использует квоту Yandex Search API и работает вне информационной системы, сертифицированной по ФЗ-152; не передавайте через поисковые запросы персональные и конфиденциальные данные. Отключите его через `ENABLE_WEB_SEARCH=false`, если интернет-поиск не требуется. Параметр `REASONING_EFFORT` по умолчанию пуст: совместимость зависит от выбранной модели.
