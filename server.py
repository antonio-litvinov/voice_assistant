import socket
import subprocess
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

from assistant_backend.config import config_with_provider_overrides, load_config
from assistant_backend.home_assistant import (
    build_device_catalog_map,
    call_service,
    get_devices,
    load_device_catalog,
    require_home_assistant,
)
from assistant_backend.llm import check_llm_provider, generate_assistant_reply, is_llm_ready
from assistant_backend.stt import check_stt_provider, is_stt_ready, transcribe_audio
from assistant_backend.tts import check_tts_provider, is_tts_ready, synthesize_speech


ROOT_DIR = Path(__file__).resolve().parent
config = load_config(ROOT_DIR)

app = Flask(__name__, static_folder=".", static_url_path="")
cached_devices = []
device_catalog = load_device_catalog(config)
device_catalog_map = build_device_catalog_map(device_catalog)


def request_config():
    return config_with_provider_overrides(
        config,
        stt_provider=request.headers.get("X-STT-Provider") or request.args.get("sttProvider"),
        tts_provider=request.headers.get("X-TTS-Provider") or request.args.get("ttsProvider"),
        llm_provider=request.headers.get("X-LLM-Provider") or request.args.get("llmProvider"),
    )


@app.route("/api/health")
def api_health():
    current_config = request_config()
    stt_ready = check_stt_provider(current_config)
    tts_ready = check_tts_provider(current_config)
    llm_ready = check_llm_provider(current_config)
    ha_ready = bool(current_config.ha_url and current_config.ha_token)

    return jsonify(
        {
            "ready": bool(ha_ready and stt_ready and tts_ready and llm_ready),
            "stt": "server" if stt_ready else "off",
            "tts": "server" if tts_ready else "off",
            "sttProvider": current_config.stt_provider,
            "ttsProvider": current_config.tts_provider,
            "llmProvider": current_config.llm_provider,
            "model": current_config.llm_model,
            "homeAssistant": ha_ready,
            "sttConfigured": is_stt_ready(current_config),
            "ttsConfigured": is_tts_ready(current_config),
            "llmConfigured": is_llm_ready(current_config),
        }
    )


@app.route("/api/devices")
def api_devices():
    try:
        current_config = request_config()
        require_home_assistant(current_config)
        return jsonify({"devices": get_devices(current_config, cached_devices, allow_cached=True, catalog_map=device_catalog_map)})
    except Exception as error:
        return Response(str(error), status=500, mimetype="text/plain")


@app.route("/api/action", methods=["POST"])
def api_action():
    try:
        current_config = request_config()
        require_home_assistant(current_config)
        body = request.get_json(silent=True) or {}
        result = call_service(
            current_config,
            body.get("domain", ""),
            body.get("service", ""),
            body.get("payload") or {},
        )
        return jsonify({"ok": True, "result": result})
    except Exception as error:
        return Response(str(error), status=500, mimetype="text/plain")


@app.route("/api/chat", methods=["POST"])
def api_chat():
    try:
        current_config = request_config()
        require_home_assistant(current_config)
        body = request.get_json(silent=True) or {}
        devices = get_devices(current_config, cached_devices, allow_cached=True, catalog_map=device_catalog_map)
        reply = generate_assistant_reply(
            config=current_config,
            transcript=body.get("transcript", ""),
            assistant_prompt=body.get("assistantPrompt", ""),
            device_hints=device_catalog,
            devices=devices,
        )
        return jsonify(reply)
    except Exception as error:
        return Response(str(error), status=500, mimetype="text/plain")


@app.route("/api/stt", methods=["POST"])
def api_stt():
    uploaded = request.files.get("file")
    if not uploaded:
        return Response("Не найден файл аудио.", status=400, mimetype="text/plain")

    try:
        text = transcribe_audio(request_config(), uploaded)
        return jsonify({"text": text})
    except Exception as error:
        return Response(str(error), status=500, mimetype="text/plain")


def build_tts_response(text: str):
    if not text:
        return Response("Пустой текст для TTS.", status=400, mimetype="text/plain")

    try:
        audio_bytes, content_type = synthesize_speech(request_config(), text)
        return Response(audio_bytes, status=200, content_type=content_type)
    except Exception as error:
        return Response(str(error), status=500, mimetype="text/plain")


@app.route("/api/tts", methods=["POST"])
def api_tts():
    body = request.get_json(silent=True) or {}
    return build_tts_response(str(body.get("text", "")).strip())


@app.route("/api/tts", methods=["GET"])
def api_tts_get():
    return build_tts_response(str(request.args.get("text", "")).strip())


@app.route("/")
def root():
    return send_from_directory(ROOT_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path: str):
    return send_from_directory(ROOT_DIR, path)


def guess_local_ip() -> str:
    try:
        result = subprocess.run(
            ["/usr/sbin/ipconfig", "getifaddr", "en0"],
            check=True,
            capture_output=True,
            text=True,
        )
        ip = result.stdout.strip()
        if ip:
            return ip
    except Exception:
        pass

    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("8.8.8.8", 80))
        return probe.getsockname()[0]
    except Exception:
        return "localhost"
    finally:
        probe.close()


if __name__ == "__main__":
    ssl_context = None
    cert_path = Path(config.https_cert_file)
    key_path = Path(config.https_key_file)

    if cert_path.exists() and key_path.exists():
        ssl_context = (str(cert_path), str(key_path))
        print(f"Home Voice server listening on https://{config.host}:{config.port}")
        print(f"Open on this Mac: https://localhost:{config.port}")
        print(f"Open on iPhone: https://{guess_local_ip()}:{config.port}")
    else:
        print(f"Home Voice server listening on http://{config.host}:{config.port}")
        print(f"Open on this Mac: http://localhost:{config.port}")
        print(f"Open on iPhone: http://{guess_local_ip()}:{config.port}")

    app.run(host=config.host, port=config.port, debug=False, ssl_context=ssl_context)
