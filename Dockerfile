# Thittam Ready: website image for Render free (512 MB RAM, 0.1 CPU).
FROM python:3.12-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Tesseract: one thread per OCR run. Extra threads only add memory and fight over Render's small CPU share.
    OMP_THREAD_LIMIT=1 \
    # Never send traces anywhere (graph state would hold names). The app also forces this off.
    LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false

# Tesseract OCR with English, Tamil and Hindi (Aadhaar cards print the "Aadhaar" word in Hindi too),
# plus the Noto Tamil font. fonts-noto-core holds every Noto script, so keep only the Tamil files.
# apt over HTTPS (some networks return 403 for plain-HTTP mirror downloads) with retries.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=5 update \
 && apt-get -o Acquire::Retries=5 install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-eng tesseract-ocr-tam tesseract-ocr-hin fonts-noto-core \
 && find /usr/share/fonts/truetype/noto -type f ! -name 'Noto*Tamil*' -delete \
 && fc-cache -f \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /code
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY rules ./rules

# Run as a normal user, not root.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin thittam
USER thittam

# Render sets PORT (default 10000); 8000 for local docker compose.
EXPOSE 8000
# One worker: each worker is a full copy of the app (OpenCV, LangGraph...), and 512 MB fits only one.
# --forwarded-allow-ips: trust the Render proxy's X-Forwarded-For, so the per-IP rate limit sees real visitors.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --forwarded-allow-ips '*'"]
