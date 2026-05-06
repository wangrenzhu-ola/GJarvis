FROM python:3.9-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GJARVIS_HOST=0.0.0.0 \
    GJARVIS_PORT=8080

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir .

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import json, urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2); data=json.load(r); raise SystemExit(0 if data.get('ok') else 1)"

CMD ["gjarvis-http", "--host", "0.0.0.0", "--port", "8080"]
