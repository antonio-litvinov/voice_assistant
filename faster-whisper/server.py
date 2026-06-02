import os
import tempfile
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory
from faster_whisper import WhisperModel


ROOT_DIR = Path(__file__).resolve().parent
HOST = os.getenv("STT_HOST", "127.0.0.1")
PORT = int(os.getenv("STT_PORT", "8765"))
MODEL_NAME = os.getenv("STT_MODEL", "medium")
COMPUTE_TYPE = os.getenv("STT_COMPUTE_TYPE", "int8")
LANGUAGE = os.getenv("STT_LANGUAGE", "ru")
BEAM_SIZE = int(os.getenv("STT_BEAM_SIZE", "5"))
BEST_OF = int(os.getenv("STT_BEST_OF", "5"))
TEMPERATURE = float(os.getenv("STT_TEMPERATURE", "0.0"))
INITIAL_PROMPT = os.getenv(
    "STT_INITIAL_PROMPT",
    "Это русская разговорная речь с командами для умного дома.",
)


app = Flask(__name__)
model_instance = None


def get_model() -> WhisperModel:
    global model_instance

    if model_instance is None:
        model_instance = WhisperModel(
            MODEL_NAME,
            device="cpu",
            compute_type=COMPUTE_TYPE,
        )

    return model_instance


def normalize_text(text: str) -> str:
    return " ".join(text.split()).strip()


@app.route("/")
def root():
    return send_from_directory(ROOT_DIR, "index.html")


@app.route("/health")
def health():
    return jsonify(
        {
            "service": "faster-whisper",
            "status": "ok",
            "model": MODEL_NAME,
            "computeType": COMPUTE_TYPE,
            "language": LANGUAGE,
            "modelLoaded": model_instance is not None,
        }
    )


@app.route("/transcribe", methods=["POST"])
def transcribe():
    uploaded = request.files.get("file")
    if not uploaded:
        return Response("Не найден файл аудио.", status=400, mimetype="text/plain")

    suffix = Path(uploaded.filename or "audio.webm").suffix or ".webm"

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        uploaded.save(temp_file.name)
        temp_path = temp_file.name

    try:
        if os.path.getsize(temp_path) < 1024:
            return Response("Запись слишком короткая для распознавания.", status=400, mimetype="text/plain")

        model = get_model()
        segments, info = model.transcribe(
            temp_path,
            language=LANGUAGE,
            beam_size=BEAM_SIZE,
            best_of=BEST_OF,
            temperature=TEMPERATURE,
            initial_prompt=INITIAL_PROMPT,
            condition_on_previous_text=False,
            vad_filter=True,
        )
        text = " ".join(segment.text.strip() for segment in segments)
        return jsonify(
            {
                "text": normalize_text(text),
                "language": info.language,
                "duration": info.duration,
            }
        )
    except Exception as error:
        message = str(error).strip() or "Не удалось распознать аудио."
        return Response(message, status=500, mimetype="text/plain")
    finally:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass


@app.route("/<path:path>")
def static_files(path: str):
    return send_from_directory(ROOT_DIR, path)


if __name__ == "__main__":
    print(f"Starting faster-whisper STT on http://{HOST}:{PORT}")
    print(f"Model: {MODEL_NAME} | compute_type: {COMPUTE_TYPE} | language: {LANGUAGE}")
    app.run(host=HOST, port=PORT, debug=False)
