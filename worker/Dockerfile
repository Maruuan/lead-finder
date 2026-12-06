FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 1001 app && mkdir -p /data/media && chown app:app /data/media
WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
RUN pip install .
USER app
EXPOSE 8000
# Command is set per service in docker-compose.yml (worker-api / worker / scheduler).
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
