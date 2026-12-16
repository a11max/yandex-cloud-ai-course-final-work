# Работа с документами и Vector Store

## 1. Поддерживаемые форматы

Массовый импорт в Vector Store принимает PDF и TXT. Пользовательский веб-интерфейс не загружает файлы. Документы помещаются оператором в `data/` на сервере и отправляются в Yandex AI Studio через CLI. Специальные локальные данные не нужно индексировать: Excel расписание читается инструментом расписания, а код лабораторных — из `data/labs/`.

## 2. Создание индекса

```bash
docker compose exec rag-app python scripts/create_vector_store.py --no-save
```

Добавьте выведенное значение `VECTOR_STORE_ID` в `.env` на хосте и перезапустите контейнер.

## 3. Массовая загрузка

```bash
# Только файлы непосредственно в data/
docker compose exec rag-app python scripts/ingest_folder.py --dir data

# Также искать во вложенных папках; data/labs исключается автоматически
docker compose exec rag-app python scripts/ingest_folder.py --dir data --recursive

# Принудительная повторная загрузка даже совпадающего содержимого
docker compose exec rag-app python scripts/ingest_folder.py --dir data --force
```

## 4. Загрузка одного файла

```bash
docker compose exec rag-app python scripts/ingest_file.py data/article.pdf
```

## 5. Идемпотентность

Скрипты вычисляют SHA-256 файла и сохраняют сведения в `storage/ingestion_manifest.json`. Если такой хеш уже есть в журнале, файл пропускается. Переименование документа без изменения содержимого не создаёт второй облачный объект.

`--force` обходит локальную проверку и повторно загружает файл. Это может создать второй облачный объект; используйте параметр осознанно.

## 6. Чанкирование

По умолчанию используется исходный статический алгоритм из ноутбука:

```json
{
  "type": "static",
  "static": {
    "max_chunk_size_tokens": 800,
    "chunk_overlap_tokens": 100
  }
}
```

Параметры меняются через `CHUNK_SIZE_TOKENS` и `CHUNK_OVERLAP_TOKENS`.

## 7. Статус индекса

```bash
# Однократная проверка
docker compose exec rag-app python scripts/check_index.py

# Ожидание завершения всех операций индексации
docker compose exec rag-app python scripts/check_index.py --watch

# Просмотр файлов индекса
docker compose exec rag-app python scripts/list_documents.py
```

Для каждого файла сервис ожидает `completed` не дольше `INGESTION_WAIT_SECONDS`. Если время истекло, скрипт сообщает текущее состояние. Дополнительная проверка возможна через `check_index.py`.

## 8. Удаление

```bash
# Удалить связь файла с Vector Store

docker compose exec rag-app python scripts/remove_document.py FILE_ID

# Также удалить файл из Files API

docker compose exec rag-app python scripts/remove_document.py FILE_ID --delete-cloud-file
```

По умолчанию удаляется документ только из индекса, исходный файл в Files API сохраняется. Локальный `ingestion_manifest.json` не переписывается автоматически; оператор должен удалить соответствующую запись по SHA-256, если планируется повторно загрузить этот файл.

## 9. Проверка ответов

```bash
docker compose exec rag-app python scripts/test_rag.py "Что говорится в документах о ...?"
```

Скрипт показывает ответ, извлечённые аннотации источников и число токенов.
