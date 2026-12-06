FROM python:3.12-slim-bookworm
WORKDIR /app
# Vosk's ARM64 library links libatomic at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/*
ARG MODEL_URL=https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip
ARG MODEL_SHA256=7c50a10866889f0ac21d912c20537a055a597ed09fc1d3e5bcd798f9f0017e48
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY scripts/fetch_model.py /tmp/fetch_model.py
RUN python /tmp/fetch_model.py "$MODEL_URL" "$MODEL_SHA256" /app/model
COPY server.py intake.py ./
COPY static/ ./static/
ENV BIND=0.0.0.0 PORT=3000 VOSK_MODEL=/app/model PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 65532:65532
EXPOSE 3000
CMD ["python", "server.py"]
