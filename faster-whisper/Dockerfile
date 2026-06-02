FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .
COPY index.html .

ENV STT_HOST=0.0.0.0
ENV STT_PORT=8765
ENV STT_MODEL=medium
ENV STT_COMPUTE_TYPE=int8
ENV STT_LANGUAGE=ru
ENV HF_HOME=/root/.cache/huggingface

EXPOSE 8765

CMD ["python", "server.py"]
