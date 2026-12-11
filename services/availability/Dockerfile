FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    URBANMOVE_SERVICE_NAME=availability

WORKDIR /app

COPY pyproject.toml README.md ./
COPY shared/ ./shared/
COPY services/__init__.py ./services/__init__.py
COPY services/availability/ ./services/availability/

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir . \
    && useradd --create-home --uid 1000 urbanmove \
    && chown -R urbanmove:urbanmove /app

USER urbanmove

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["uvicorn", "services.availability.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
