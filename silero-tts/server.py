import io
import os
from pathlib import Path

import soundfile as sf
import torch
from flask import Flask, Response, jsonify, request, send_from_directory


ROOT_DIR = Path(__file__).resolve().parent
HOST = os.getenv("TTS_HOST", "127.0.0.1")
PORT = int(os.getenv("TTS_PORT", "8766"))
LANGUAGE = os.getenv("TTS_LANGUAGE", "ru")
MODEL_ID = os.getenv("TTS_MODEL_ID", "v4_ru")
SPEAKER = os.getenv("TTS_SPEAKER", "kseniya")
SAMPLE_RATE = int(os.getenv("TTS_SAMPLE_RATE", "48000"))
PUT_ACCENT = os.getenv("TTS_PUT_ACCENT", "true").lower() == "true"
PUT_YO = os.getenv("TTS_PUT_YO", "true").lower() == "true"

AVAILABLE_SPEAKERS = ["aidar", "baya", "kseniya", "eugene", "xenia"]

app = Flask(__name__)
model_instance = None


def get_model():
    global model_instance

    if model_instance is None:
        model_instance, _ = torch.hub.load(
            repo_or_dir="snakers4/silero-models",
            model="silero_tts",
            language=LANGUAGE,
            speaker=MODEL_ID,
        )
        model_instance.to(torch.device("cpu"))

    return model_instance


def normalize_text(text: str) -> str:
    return " ".join(text.split()).strip()


def normalize_speaker(speaker: str) -> str:
    candidate = (speaker or "").strip().lower()
    if candidate in AVAILABLE_SPEAKERS:
        return candidate
    return SPEAKER


def build_wav_response(text: str, speaker: str):
    normalized_text = normalize_text(text)
    if not normalized_text:
        return Response("Не передан текст.", status=400, mimetype="text/plain")

    try:
        model = get_model()
        audio = model.apply_tts(
            text=normalized_text,
            speaker=normalize_speaker(speaker),
            sample_rate=SAMPLE_RATE,
            put_accent=PUT_ACCENT,
            put_yo=PUT_YO,
        )

        buffer = io.BytesIO()
        sf.write(buffer, audio.numpy(), SAMPLE_RATE, format="WAV")
        buffer.seek(0)

        return Response(
            buffer.read(),
            mimetype="audio/wav",
            headers={
                "Content-Disposition": 'inline; filename="speech.wav"',
                "Cache-Control": "no-store",
            },
        )
    except Exception as error:
        return Response(str(error), status=500, mimetype="text/plain")


@app.route("/")
def root():
    return send_from_directory(ROOT_DIR, "index.html")


@app.route("/health")
def health():
    return jsonify(
        {
            "service": "silero-tts",
            "status": "ok",
            "language": LANGUAGE,
            "modelId": MODEL_ID,
            "speaker": SPEAKER,
            "sampleRate": SAMPLE_RATE,
            "modelLoaded": model_instance is not None,
            "speakers": AVAILABLE_SPEAKERS,
        }
    )


@app.route("/speakers")
def speakers():
    return jsonify({"speakers": AVAILABLE_SPEAKERS, "default": SPEAKER})


@app.route("/synthesize", methods=["POST"])
def synthesize_post():
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        text = str(payload.get("text", "")).strip()
        speaker = str(payload.get("speaker", SPEAKER)).strip()
    else:
        text = str(request.form.get("text", "")).strip()
        speaker = str(request.form.get("speaker", SPEAKER)).strip()

    return build_wav_response(text, speaker)


@app.route("/synthesize", methods=["GET"])
def synthesize_get():
    text = str(request.args.get("text", "")).strip()
    speaker = str(request.args.get("speaker", SPEAKER)).strip()
    return build_wav_response(text, speaker)


@app.route("/<path:path>")
def static_files(path: str):
    return send_from_directory(ROOT_DIR, path)


if __name__ == "__main__":
    print(f"Starting silero-tts on http://{HOST}:{PORT}")
    print(f"Model: {MODEL_ID} | speaker: {SPEAKER} | language: {LANGUAGE}")
    app.run(host=HOST, port=PORT, debug=False)
