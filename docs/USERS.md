# Пользователи и учётные записи

## 1. Принцип

Самостоятельная регистрация отключена. Пользователь получает логин и временный пароль от администратора. При первом входе сервер требует сменить пароль. Пароли хранятся в SQLite только в виде Argon2id-хешей.

## 2. Формат CSV

Скопируйте шаблон:

```bash
cp examples/users_example.csv examples/users.csv
```

Столбцы:

| Поле | Обязательное | Назначение |
|---|---|---|
| `login` | да | Логин, 3–64 символа: латиница, цифры, `.`, `_`, `-` |
| `display_name` | да | Отображаемое имя |
| `daily_limit` | да | Суточная квота запросов; пустое значение заменяется настройкой по умолчанию |
| `monthly_limit` | да | Месячная квота запросов; пустое значение заменяется настройкой по умолчанию |
| `monthly_token_limit` | да, но может быть пустым | Месячная квота суммарных токенов; пусто — только учёт, без отдельной токенной блокировки |
| `is_active` | да | `true` или `false` |

Пример:

```csv
login,display_name,daily_limit,monthly_limit,monthly_token_limit,is_active
student001,Иван Иванов,30,500,,true
staff001,Сотрудник,60,1000,150000,true
```

## 3. Проверка и импорт

Сначала запустите проверку без изменений:

```bash
docker compose exec rag-app python scripts/import_users.py examples/users.csv --dry-run
```

Затем создайте новые учётные записи:

```bash
docker compose exec rag-app python scripts/import_users.py examples/users.csv --generate-passwords
```

Временные пароли сохраняются в `storage/credentials_ГГГГММДД_ЧЧММСС.csv`, файл доступен на хосте. У него выставляются права только для владельца (0600). Передайте данные пользователям защищённым способом и удалите CSV:

```bash
rm storage/credentials_*.csv
```

Не храните временные пароли в обычной таблице пользователей и не пересылайте их общедоступным способом.

По умолчанию существующие учётные записи пропускаются — повторный импорт не сбросит пароль и не изменит лимиты.

Чтобы явно обновить имя, квоты и статус уже существующих пользователей (пароли не затрагиваются):

```bash
docker compose exec rag-app python scripts/import_users.py examples/users.csv --generate-passwords --update-existing
```

## 4. Управление через CLI

```bash
# Список

docker compose exec rag-app python scripts/manage_users.py list

# Блокировка / разблокировка

docker compose exec rag-app python scripts/manage_users.py disable student001
docker compose exec rag-app python scripts/manage_users.py enable student001

# Сгенерировать новый временный пароль

docker compose exec rag-app python scripts/manage_users.py set-password student001

# Задать свой временный пароль (минимум 12 символов)
docker compose exec rag-app python scripts/manage_users.py set-password student001 --password 'ДЛИННЫЙ_СЛУЧАЙНЫЙ_ПАРОЛЬ'

# Изменить квоты

docker compose exec rag-app python scripts/manage_users.py set-limits student001 --daily 30 --monthly 500 --tokens 120000

# Отключить отдельную токенную квоту

docker compose exec rag-app python scripts/manage_users.py set-limits student001 --tokens 0

# Завершить все активные сессии пользователя

docker compose exec rag-app python scripts/revoke_sessions.py student001
```

Для блокировки пользователя все его активные сессии также отзываются.

## 5. Сессии

По умолчанию:
- 60 минут бездействия до истечения сессии;
- 12 часов абсолютного срока жизни;
- до 5 неудачных входов за 15 минут для пары логин/IP.

Изменяются через `.env`. Текущая cookie HttpOnly, Secure в production и SameSite=Lax.
