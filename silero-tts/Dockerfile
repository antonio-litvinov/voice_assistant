FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .
COPY index.html .

ENV TTS_HOST=0.0.0.0
ENV TTS_PORT=8766
ENV TTS_LANGUAGE=ru
ENV TTS_MODEL_ID=v4_ru
ENV TTS_SPEAKER=kseniya
ENV TTS_SAMPLE_RATE=48000
ENV TTS_PUT_ACCENT=true
ENV TTS_PUT_YO=true
ENV TORCH_HOME=/root/.cache/torch

EXPOSE 8766

CMD ["python", "server.py"]
