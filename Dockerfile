FROM docker.io/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
RUN groupadd --gid 10001 parking \
    && useradd --uid 10001 --gid parking --no-create-home --home-dir /nonexistent parking \
    && mkdir /data \
    && chown parking:parking /data \
    && chmod 0700 /data

COPY server/requirements.txt server/requirements.txt
RUN python -m pip install --no-cache-dir -r server/requirements.txt
COPY --chown=root:root server/ server/

USER 10001:10001
EXPOSE 3001
STOPSIGNAL SIGTERM
CMD ["gunicorn", "--bind", "0.0.0.0:3001", "--workers", "2", "--threads", "4", "--timeout", "30", "--graceful-timeout", "30", "--worker-tmp-dir", "/tmp", "--no-control-socket", "--error-logfile", "-", "--forwarded-allow-ips", "", "server.web:create_app()"]
