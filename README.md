# Home Voice

Простой голосовой ассистент для Home Assistant с отдельными сервисами `STT`, `TTS` и `LLM`.

## Архитектура

Теперь основной backend работает как оркестратор:

`frontend -> server.py -> STT / LLM / Home Assistant / TTS`

Это значит:

- `STT` может быть внешним API или локальным REST-сервисом;
- `TTS` тоже может быть внешним API или локальным REST-сервисом;
- `LLM` подключается отдельно;
- основной код не зависит жёстко от одного провайдера.

## Файлы backend

- [server.py](/Users/antonio/assist/server.py) — маршруты и orchestration
- [assistant_backend/config.py](/Users/antonio/assist/assistant_backend/config.py) — конфиг и `.env`
- [assistant_backend/stt.py](/Users/antonio/assist/assistant_backend/stt.py) — STT провайдеры
- [assistant_backend/tts.py](/Users/antonio/assist/assistant_backend/tts.py) — TTS провайдеры
- [assistant_backend/llm.py](/Users/antonio/assist/assistant_backend/llm.py) — LLM провайдер
- [assistant_backend/home_assistant.py](/Users/antonio/assist/assistant_backend/home_assistant.py) — вызовы Home Assistant

## Конфиг

Пример лежит в [.env.example](/Users/antonio/assist/.env.example).

Вариант с локальными `faster-whisper`, `silero-tts` и `Ollama`:

```env
PORT=4173
HOST=0.0.0.0

HA_URL=http://192.168.1.115:8123
HA_TOKEN=...

STT_PROVIDER=http
STT_BASE_URL=http://127.0.0.1:8765

TTS_PROVIDER=http
TTS_BASE_URL=http://127.0.0.1:8766

LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434
LLM_API_KEY=
LLM_MODEL=qwen3:4b
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=160
LLM_THINK=false
```

Вариант с внешними STT/TTS и OpenAI:

```env
STT_PROVIDER=elevenlabs
STT_API_KEY=...
STT_MODEL=scribe_v2
STT_LANGUAGE=rus

TTS_PROVIDER=elevenlabs
TTS_API_KEY=...
TTS_VOICE_ID=...
TTS_MODEL=eleven_multilingual_v2
TTS_LANGUAGE=ru

LLM_PROVIDER=openai
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=...
LLM_MODEL=gpt-4.1-mini
```

## LLM провайдеры

Сейчас backend умеет:

- `LLM_PROVIDER=ollama`
- `LLM_PROVIDER=openai`

Для быстрого голосового сценария с `Ollama` лучше начинать с:

- `LLM_THINK=false`
- `LLM_TEMPERATURE=0.1`
- `LLM_MAX_TOKENS=160`

## Сертификаты (HTTPS)

HTTPS нужен для доступа с iPhone: браузер на iOS не разрешает микрофон на HTTP-страницах.

Сервер ищет сертификат автоматически по путям:

```text
certs/home-voice-cert.pem
certs/home-voice-key.pem
```

Если файлов нет — сервер стартует по HTTP. Пути можно переопределить через `HTTPS_CERT_FILE` и `HTTPS_KEY_FILE` в `.env.local`.

### Генерация самоподписанного сертификата

Нужен `mkcert` — он создаёт сертификат, которому доверяет macOS и iOS после установки корневого CA.

**Шаг 1. Установить mkcert**

```bash
brew install mkcert
```

**Шаг 2. Установить корневой CA в систему**

```bash
mkcert -install
```

Это добавляет корневой CA в Keychain на Mac. Без этого шага браузер будет показывать предупреждение.

**Шаг 3. Узнать локальный IP Mac**

```bash
ipconfig getifaddr en0
```

Например: `192.168.1.42`

**Шаг 4. Выпустить сертификат**

```bash
cd /Users/antonio/assist/certs
mkcert \
  -cert-file home-voice-cert.pem \
  -key-file home-voice-key.pem \
  localhost 127.0.0.1 192.168.1.42
```

Замените `192.168.1.42` на ваш IP из шага 3. Сертификат будет действителен для всех указанных адресов.

В папке `certs/` появятся три файла:

```text
home-voice-cert.pem     — сертификат (публичный)
home-voice-key.pem      — ключ (приватный)
home-voice-rootCA.cer   — корневой CA для iPhone (экспортировать вручную)
```

**Шаг 5. Установить корневой CA на iPhone**

Чтобы Safari на iPhone доверял сертификату:

1. Найти файл корневого CA mkcert:

```bash
mkcert -CAROOT
```

Обычно это `~/Library/Application Support/mkcert/`.

2. Скопировать `rootCA.pem` в папку `certs/` под именем `home-voice-rootCA.cer`:

```bash
cp "$(mkcert -CAROOT)/rootCA.pem" /Users/antonio/assist/certs/home-voice-rootCA.cer
```

3. Открыть файл на iPhone — через AirDrop, почту или по ссылке. iOS предложит установить профиль.

4. Перейти в **Настройки → Основные → VPN и управление устройством** и установить профиль.

5. Перейти в **Настройки → Основные → Доверие сертификатам** и включить доверие к корневому CA mkcert.

После этого Safari будет открывать `https://192.168.1.42:4173` без предупреждений и разрешит доступ к микрофону.

## Запуск

```bash
cd /Users/antonio/assist
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

## Проверки

Health:

```bash
curl -ks https://127.0.0.1:4173/api/health
```

Devices:

```bash
curl -ks https://127.0.0.1:4173/api/devices
```

TTS:

```bash
curl -ks -X POST https://127.0.0.1:4173/api/tts \
  -H 'Content-Type: application/json' \
  --data '{"text":"Проверка голоса"}' \
  -o /tmp/home-voice-check.wav
```

STT:

```bash
curl -ks -X POST https://127.0.0.1:4173/api/stt \
  -F 'file=@/tmp/home-voice-check.wav'
```
