import shutil
import subprocess

import requests

from assistant_backend.utils import normalize_tts_text


def is_tts_ready(config) -> bool:
    if config.tts_provider == "http":
        return bool(config.tts_base_url)
    if config.tts_provider == "elevenlabs":
        return bool(config.tts_api_key and config.tts_voice_id)
    return False


def check_tts_provider(config) -> bool:
    if not is_tts_ready(config):
        return False

    if config.tts_provider == "http":
        try:
            response = requests.get(f"{config.tts_base_url}/health", timeout=3)
            return response.ok
        except Exception:
            return False

    return True


def convert_wav_to_mp3(audio_bytes: bytes) -> tuple[bytes, str]:
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        return audio_bytes, "audio/wav"

    process = subprocess.run(
        [
            ffmpeg_path,
            "-v",
            "error",
            "-i",
            "pipe:0",
            "-f",
            "mp3",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "128k",
            "pipe:1",
        ],
        input=audio_bytes,
        capture_output=True,
        check=False,
    )

    if process.returncode != 0 or not process.stdout:
        return audio_bytes, "audio/wav"

    return process.stdout, "audio/mpeg"


def synthesize_speech(config, text: str) -> tuple[bytes, str]:
    normalized = normalize_tts_text(text)

    if config.tts_provider == "http":
        response = requests.post(
            f"{config.tts_base_url}/synthesize",
            headers={
                **({"Authorization": f"Bearer {config.tts_api_key}"} if config.tts_api_key else {}),
                "Content-Type": "application/json",
            },
            json={"text": normalized},
            timeout=120,
        )
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "audio/wav")
        if "wav" in content_type.lower():
            return convert_wav_to_mp3(response.content)
        return response.content, content_type

    if config.tts_provider == "elevenlabs":
        response = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{config.tts_voice_id}",
            headers={"xi-api-key": config.tts_api_key, "Content-Type": "application/json"},
            json={
                "text": normalized,
                "model_id": config.tts_model,
                "language_code": config.tts_language,
            },
            params={"output_format": config.tts_output_format},
            timeout=120,
        )
        response.raise_for_status()
        return response.content, "audio/mpeg"

    raise RuntimeError(f"Неизвестный TTS_PROVIDER: {config.tts_provider}")
