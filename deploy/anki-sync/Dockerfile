FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates curl && \
    rm -rf /var/lib/apt/lists/* && \
    pip install --no-cache-dir anki==26.9.5 && \
    python -c "import anki.syncserver; print('anki.syncserver import OK')"

RUN groupadd -g 10001 ankiuser && \
    useradd -u 10001 -g 10001 -m -s /usr/sbin/nologin ankiuser && \
    mkdir -p /data && \
    chown -R 10001:10001 /data

USER 10001:10001

WORKDIR /data

EXPOSE 8080

CMD ["python", "-m", "anki.syncserver"]
