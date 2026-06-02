import io

import requests

from assistant_backend.utils import normalize_whitespace


def is_stt_ready(config) -> bool:
    if config.stt_provider == "http":
        return bool(config.stt_base_url)
    if config.stt_provider == "elevenlabs":
        return bool(config.stt_api_key)
    return False


def check_stt_provider(config) -> bool:
    if not is_stt_ready(config):
        return False

    if config.stt_provider == "http":
        try:
            response = requests.get(f"{config.stt_base_url}/health", timeout=3)
            return response.ok
        except Exception:
            return False

    return True


def _uploaded_file_tuple(filename: str, content_type: str, file_bytes: bytes):
    return (
        filename or "voice-message.webm",
        io.BytesIO(file_bytes),
        content_type or "application/octet-stream",
    )


def transcribe_audio(config, uploaded_file) -> str:
    file_bytes = uploaded_file.read()
    filename = uploaded_file.filename or "voice-message.webm"
    content_type = uploaded_file.mimetype or "application/octet-stream"

    if len(file_bytes) < 1024:
        raise RuntimeError("Запись получилась слишком короткой. Удерживайте кнопку чуть дольше.")

    if config.stt_provider == "http":
        response = requests.post(
            f"{config.stt_base_url}/transcribe",
            headers={"Authorization": f"Bearer {config.stt_api_key}"} if config.stt_api_key else {},
            files={"file": _uploaded_file_tuple(filename, content_type, file_bytes)},
            data={"language": config.stt_language},
            timeout=300,
        )
        if not response.ok:
          message = response.text.strip() or f"STT service error {response.status_code}"
          raise RuntimeError(message)
        payload = response.json()
        return normalize_whitespace(payload.get("text", ""))

    if config.stt_provider == "elevenlabs":
        response = requests.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": config.stt_api_key},
            files={"file": _uploaded_file_tuple(filename, content_type, file_bytes)},
            data={
                "model_id": config.stt_model,
                "language_code": config.stt_language,
                "tag_audio_events": str(config.stt_tag_audio_events).lower(),
                "no_verbatim": str(config.stt_no_verbatim).lower(),
            },
            timeout=300,
        )
        if not response.ok:
            message = response.text.strip() or f"STT service error {response.status_code}"
            raise RuntimeError(message)
        payload = response.json()
        return normalize_whitespace(payload.get("text", ""))

    raise RuntimeError(f"Неизвестный STT_PROVIDER: {config.stt_provider}")
