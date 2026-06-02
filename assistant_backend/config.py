import os
from dataclasses import dataclass, replace
from pathlib import Path


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if key and key not in os.environ:
            os.environ[key] = value


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() == "true"


@dataclass
class AppConfig:
    root_dir: Path
    host: str
    port: int
    ha_url: str
    ha_token: str
    stt_provider: str
    stt_base_url: str
    stt_api_key: str
    stt_model: str
    stt_language: str
    stt_tag_audio_events: bool
    stt_no_verbatim: bool
    tts_provider: str
    tts_base_url: str
    tts_api_key: str
    tts_voice_id: str
    tts_model: str
    tts_language: str
    tts_output_format: str
    llm_provider: str
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_temperature: float
    llm_max_tokens: int
    llm_think: bool
    devices_catalog_file: str
    https_cert_file: str
    https_key_file: str


def load_config(root_dir: Path) -> AppConfig:
    load_env_file(root_dir / ".env.local")

    return AppConfig(
        root_dir=root_dir,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "4173")),
        ha_url=os.getenv("HA_URL", "").rstrip("/"),
        ha_token=os.getenv("HA_TOKEN", ""),
        stt_provider=os.getenv("STT_PROVIDER", "elevenlabs").strip().lower(),
        stt_base_url=os.getenv("STT_BASE_URL", "").rstrip("/"),
        stt_api_key=os.getenv("STT_API_KEY", "") or os.getenv("ELEVENLABS_API_KEY", ""),
        stt_model=os.getenv("STT_MODEL", "scribe_v2"),
        stt_language=os.getenv("STT_LANGUAGE", "rus"),
        stt_tag_audio_events=env_bool("STT_TAG_AUDIO_EVENTS", False),
        stt_no_verbatim=env_bool("STT_NO_VERBATIM", False),
        tts_provider=os.getenv("TTS_PROVIDER", "elevenlabs").strip().lower(),
        tts_base_url=os.getenv("TTS_BASE_URL", "").rstrip("/"),
        tts_api_key=os.getenv("TTS_API_KEY", "") or os.getenv("ELEVENLABS_API_KEY", ""),
        tts_voice_id=os.getenv("TTS_VOICE_ID", "") or os.getenv("ELEVENLABS_TTS_VOICE_ID", ""),
        tts_model=os.getenv("TTS_MODEL", "eleven_multilingual_v2"),
        tts_language=os.getenv("TTS_LANGUAGE", "ru"),
        tts_output_format=os.getenv("TTS_OUTPUT_FORMAT", "mp3_44100_128"),
        llm_provider=os.getenv("LLM_PROVIDER", "openai").strip().lower(),
        llm_base_url=os.getenv("LLM_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/"),
        llm_api_key=os.getenv("LLM_API_KEY", "") or os.getenv("OPENAI_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", os.getenv("OPENAI_MODEL", "gpt-4.1-mini")),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.1")),
        llm_max_tokens=int(os.getenv("LLM_MAX_TOKENS", "160")),
        llm_think=env_bool("LLM_THINK", False),
        devices_catalog_file=os.getenv("DEVICES_CATALOG_FILE", str(root_dir / "devices.json")),
        https_cert_file=os.getenv("HTTPS_CERT_FILE", str(root_dir / "certs" / "home-voice-cert.pem")),
        https_key_file=os.getenv("HTTPS_KEY_FILE", str(root_dir / "certs" / "home-voice-key.pem")),
    )


def config_with_provider_overrides(
    config: AppConfig,
    *,
    stt_provider: str | None = None,
    tts_provider: str | None = None,
    llm_provider: str | None = None,
) -> AppConfig:
    normalized_stt = (stt_provider or "").strip().lower()
    normalized_tts = (tts_provider or "").strip().lower()
    normalized_llm = (llm_provider or "").strip().lower()

    next_stt_provider = "http" if normalized_stt == "local" else (normalized_stt or config.stt_provider)
    next_tts_provider = "http" if normalized_tts == "local" else (normalized_tts or config.tts_provider)
    next_llm_provider = "ollama" if normalized_llm == "local" else (normalized_llm or config.llm_provider)

    next_llm_base_url = config.llm_base_url
    next_llm_api_key = config.llm_api_key
    next_llm_model = config.llm_model

    if next_llm_provider == "openai":
        next_llm_base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        next_llm_api_key = os.getenv("OPENAI_API_KEY", "") or config.llm_api_key
        next_llm_model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    elif next_llm_provider == "ollama":
        next_llm_base_url = os.getenv("LLM_BASE_URL", config.llm_base_url).rstrip("/")
        next_llm_api_key = os.getenv("LLM_API_KEY", "") or config.llm_api_key
        next_llm_model = os.getenv("LLM_MODEL", config.llm_model)

    return replace(
        config,
        stt_provider=next_stt_provider,
        tts_provider=next_tts_provider,
        llm_provider=next_llm_provider,
        llm_base_url=next_llm_base_url,
        llm_api_key=next_llm_api_key,
        llm_model=next_llm_model,
    )
