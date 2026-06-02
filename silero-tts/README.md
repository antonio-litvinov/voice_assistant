# silero-tts

Отдельный маленький локальный сервис синтеза речи для Mac.

Цель этой папки: поднять `Silero TTS` отдельно от основного приложения, спокойно проверить локально качество голоса и понять, как устроен TTS-сервис с простым REST API.

## Что делает сервис

Сервис поднимает:

- простую веб-страницу для проверки в браузере;
- `GET /health`
- `GET /speakers`
- `GET /synthesize`
- `POST /synthesize`

Через браузер можно:

- ввести текст;
- выбрать голос;
- получить локальный аудиоответ;
- сразу прослушать его на странице.

## Почему так проще

Мы специально не смешиваем это с iPhone, STT, Home Assistant и LLM.

Сначала хотим понять только одну вещь:

- как локально поднять `Silero TTS`;
- как он принимает текст;
- как он возвращает аудио;
- какое качество и скорость получаются на Mac.

## Файлы

- [server.py](/Users/antonio/assist/silero-tts/server.py) — сам сервис
- [requirements.txt](/Users/antonio/assist/silero-tts/requirements.txt) — минимальные зависимости

## Шаг 1. Создать отдельное окружение

```bash
cd /Users/antonio/assist/silero-tts
~/.pyenv/versions/3.11.7/bin/python3.11 -m venv .venv
source .venv/bin/activate
```

Почему именно так:

- на Mac проще держать TTS отдельно от основного проекта;
- `Python 3.11` обычно самый спокойный вариант для таких библиотек.

## Шаг 2. Установить зависимости

```bash
pip install -r requirements.txt
```

## Шаг 3. Запустить сервис

```bash
python server.py
```

По умолчанию он стартует на:

```text
http://127.0.0.1:8766
```

После запуска можно открыть в браузере:

```text
http://127.0.0.1:8766
```

## Шаг 4. Проверить health

```bash
curl -s http://127.0.0.1:8766/health
```

Ожидаемый ответ:

```json
{
  "service": "silero-tts",
  "status": "ok",
  "language": "ru",
  "modelId": "v4_ru",
  "speaker": "kseniya",
  "sampleRate": 48000,
  "modelLoaded": false,
  "speakers": ["aidar", "baya", "kseniya", "eugene", "xenia"]
}
```

`modelLoaded=false` до первого синтеза — это нормально. Модель загружается лениво.

## Шаг 5. Проверить синтез

Прямой запрос:

```bash
curl -s "http://127.0.0.1:8766/synthesize?text=Привет%20это%20проверка&speaker=kseniya" \
  -o /tmp/silero-test.wav
```

Или через POST:

```bash
curl -s -X POST http://127.0.0.1:8766/synthesize \
  -H 'Content-Type: application/json' \
  --data '{"text":"Привет, это локальная проверка синтеза речи.","speaker":"kseniya"}' \
  -o /tmp/silero-test.wav
```

После этого файл можно открыть любым плеером:

```bash
afplay /tmp/silero-test.wav
```

## Полезные настройки

Сервис настраивается через переменные окружения:

- `TTS_HOST` — хост, по умолчанию `127.0.0.1`
- `TTS_PORT` — порт, по умолчанию `8766`
- `TTS_LANGUAGE` — язык, по умолчанию `ru`
- `TTS_MODEL_ID` — модель, по умолчанию `v4_ru`
- `TTS_SPEAKER` — голос по умолчанию, по умолчанию `kseniya`
- `TTS_SAMPLE_RATE` — частота, по умолчанию `48000`
- `TTS_PUT_ACCENT` — ставить ударения, по умолчанию `true`
- `TTS_PUT_YO` — нормализовать `ё`, по умолчанию `true`

## Что важно понимать

- первая загрузка может быть долгой, потому что `torch.hub` подтянет код и модель;
- модель не лежит в проекте: Silero подтянется автоматически при первом реальном синтезе;
- обычно кэш окажется в `~/.cache/torch/`;
- после первого прогрева следующие запросы будут быстрее.

## Docker

Если хотите держать сервис как отдельный долгоживущий REST endpoint, его удобно запускать в Docker.

Главная идея:

- контейнер содержит код и зависимости;
- кэш `torch` хранится снаружи, на вашем Mac;
- новые контейнеры используют уже скачанную модель и не качают её заново.

### Файлы

- [Dockerfile](/Users/antonio/assist/silero-tts/Dockerfile)
- [docker-compose.yml](/Users/antonio/assist/silero-tts/docker-compose.yml)
- [.dockerignore](/Users/antonio/assist/silero-tts/.dockerignore)

### Запуск через docker compose

```bash
cd /Users/antonio/assist/silero-tts
docker compose up --build
```

### Запуск через docker run

```bash
cd /Users/antonio/assist/silero-tts
docker build -t silero-tts .
docker run --rm \
  -p 8766:8766 \
  -e TTS_LANGUAGE=ru \
  -e TTS_MODEL_ID=v4_ru \
  -e TTS_SPEAKER=kseniya \
  -e TTS_SAMPLE_RATE=48000 \
  -e TTS_PUT_ACCENT=true \
  -e TTS_PUT_YO=true \
  -e TORCH_HOME=/root/.cache/torch \
  -v ~/.cache/torch:/root/.cache/torch \
  silero-tts
```

### REST endpoints

- `GET /health`
- `GET /speakers`
- `GET /synthesize`
- `POST /synthesize`
- `GET /`
