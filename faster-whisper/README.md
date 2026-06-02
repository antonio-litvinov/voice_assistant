# faster-whisper

Отдельный маленький сервис распознавания речи для Mac.

Цель этой папки: поднять `faster-whisper` отдельно от основного приложения, спокойно проверить его локально и понять, как он работает.

## Что делает сервис

Сервис поднимает:

- простую веб-страницу для проверки в браузере;
- `POST /transcribe`

Через браузер можно:

- записать голос с микрофона на MacBook;
- отправить готовый аудиофайл;
- увидеть распознанный текст прямо на странице.

## Почему так проще

Мы специально не смешиваем это с iPhone, TTS, Home Assistant и OpenAI.

Сначала хотим понять только одну вещь:

- как локально поднять `faster-whisper`
- как он принимает файл
- как он отвечает
- какое качество и скорость получаются на Mac

## Файлы

- [server.py](/Users/antonio/assist/faster-whisper/server.py) — сам сервис
- [requirements.txt](/Users/antonio/assist/faster-whisper/requirements.txt) — минимальные зависимости

## Шаг 1. Создать отдельное окружение

```bash
cd /Users/antonio/assist/faster-whisper
~/.pyenv/versions/3.11.7/bin/python3.11 -m venv .venv
source .venv/bin/activate
```

Почему именно так:

- на Mac `faster-whisper` обычно стабильнее заводится на `Python 3.11`;
- у вас эта версия уже установлена через `pyenv`.

## Шаг 2. Установить зависимости

```bash
pip install -r requirements.txt
```

## Шаг 3. Запустить сервис

```bash
STT_MODEL=small python server.py
```

По умолчанию он стартует на:

```text
http://127.0.0.1:8765
```

После запуска можно открыть в браузере:

```text
http://127.0.0.1:8765
```

Там будет простая веб-морда для проверки.

## Шаг 4. Проверить health

```bash
curl -s http://127.0.0.1:8765/health
```

Ожидаемый ответ:

```json
{
  "service": "faster-whisper",
  "status": "ok",
  "model": "small",
  "computeType": "int8",
  "language": "ru",
  "modelLoaded": false
}
```

`modelLoaded=false` до первого распознавания — это нормально. Модель загружается лениво.

## Шаг 5. Проверить распознавание

Нужен любой локальный аудиофайл: `wav`, `mp3`, `m4a`, `webm`.

Пример:

```bash
curl -s -X POST http://127.0.0.1:8765/transcribe \
  -F 'file=@/path/to/your-audio-file.m4a'
```

Ожидаемый ответ:

```json
{
  "text": "включи свет на кухне",
  "language": "ru",
  "duration": 2.8
}
```

## Полезные настройки

Сервис настраивается через переменные окружения:

- `STT_HOST` — хост, по умолчанию `127.0.0.1`
- `STT_PORT` — порт, по умолчанию `8765`
- `STT_MODEL` — модель, по умолчанию `medium`
- для первого старта я рекомендую `small`, чтобы быстрее проверить весь пайплайн
- `STT_COMPUTE_TYPE` — по умолчанию `int8`
- `STT_LANGUAGE` — по умолчанию `ru`

Пример запуска с другой моделью:

```bash
STT_MODEL=small python server.py
```

## Что важно понимать

- первый запуск может быть долгим, потому что модель скачивается;
- модель не лежит в проекте: `faster-whisper` подтянет её автоматически при первом реальном распознавании;
- обычно она оказывается в кэше Hugging Face, например в `~/.cache/huggingface/`;
- после первого прогрева сервис работает заметно быстрее;
- `medium` — хороший стартовый баланс качества и скорости;
- если захотите быстрый тест, можно попробовать `small`.

Как понять, что идёт первая загрузка, а не зависание:

- первый `POST /transcribe` заметно дольше обычного;
- в `~/.cache/huggingface/` появляется кэш модели;
- после первого успешного распознавания следующие запросы становятся быстрее.

## Следующий шаг

Когда этот сервис будет понятен и стабилен, следующим отдельным шагом можно будет:

1. либо подключить его к основному приложению как внешний STT endpoint;
2. либо сделать ещё одну такую же отдельную папку для локального TTS.

## Docker

Если хотите держать сервис как отдельный долгоживущий REST endpoint, его удобно запускать в Docker.

Главная идея:

- контейнер содержит код и зависимости;
- кэш моделей Hugging Face хранится снаружи, на вашем Mac;
- новые контейнеры используют уже скачанную модель и не качают её заново.

### Файлы

- [Dockerfile](/Users/antonio/assist/faster-whisper/Dockerfile)
- [docker-compose.yml](/Users/antonio/assist/faster-whisper/docker-compose.yml)
- [.dockerignore](/Users/antonio/assist/faster-whisper/.dockerignore)

### Важный момент про кэш модели

Контейнер смотрит в:

```text
/root/.cache/huggingface
```

А с хоста туда примонтируется ваш обычный кэш:

```text
~/.cache/huggingface
```

Это значит:

- если вы уже прогрели `medium` на Mac, контейнер увидит этот кэш;
- если кэша ещё нет, модель скачается один раз и останется на хосте;
- при пересоздании контейнера модель не потеряется.

### Запуск через docker compose

```bash
cd /Users/antonio/assist/faster-whisper
docker compose up --build
```

Сервис будет доступен на:

```text
http://127.0.0.1:8765
```

### Запуск через docker run

```bash
cd /Users/antonio/assist/faster-whisper
docker build -t faster-whisper .
docker run --rm \
  -p 8765:8765 \
  -e STT_MODEL=medium \
  -e STT_COMPUTE_TYPE=int8 \
  -e STT_LANGUAGE=ru \
  -e HF_HOME=/root/.cache/huggingface \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  faster-whisper
```

### REST endpoints

После запуска у вас будут такие endpoints:

- `GET /health`
- `POST /transcribe`
- `GET /` — простая веб-страница для ручной проверки

### Примеры вызова

Health:

```bash
curl -s http://127.0.0.1:8765/health
```

Transcribe:

```bash
curl -s -X POST http://127.0.0.1:8765/transcribe \
  -F 'file=@/tmp/home-voice-check.mp3'
```

### Для будущих вызовов

Это уже нормальный независимый REST-сервис, к которому потом можно обращаться:

- из браузера;
- из основного backend;
- из Home Assistant automations;
- из другого контейнера в `docker compose`.
