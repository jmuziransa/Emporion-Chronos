# The Python core (tier 3) — Plan §12.
FROM python:3.12-slim

# A non-root runtime user: the core writes Parquet into /data and nothing else,
# and a compromised adapter inheriting root inside the container is a needless
# escalation (§23's hardening posture). The data volume is created and owned
# here so a mounted volume inherits the right owner on first run.
RUN useradd --create-home --uid 10001 emporion \
    && mkdir -p /data /srv \
    && chown -R emporion:emporion /data /srv

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=emporion:emporion app ./app

ENV EMPORION_DATABASE_URL=sqlite:////data/emporion.db \
    EMPORION_ARCHIVE_ROOT=/data/parquet \
    PYTHONUNBUFFERED=1
VOLUME /data

USER emporion
EXPOSE 8000

# The core's own probe: it answers only when the app is up *and* the hot store
# answers, which is the check the compose file's dependents care about.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import json,urllib.request,os,sys; \
u='http://127.0.0.1:'+os.environ.get('PORT','8000')+'/api/health'; \
sys.exit(0 if json.load(urllib.request.urlopen(u, timeout=4)).get('status')=='ok' else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
