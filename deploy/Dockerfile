# TradeBrain autopilot + control server. Pure stdlib Python: no pip install needed.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=Asia/Kolkata
WORKDIR /app
# non-root user; the mounted journal/ must be writable by uid 10001 (see deploy/README.md)
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin tradebrain
COPY tradebrain/ tradebrain/
COPY brain/ brain/
COPY docs/data/ docs/data/
# journal/ (state, tokens, trades) and brain/config.local.json are mounted as volumes: never baked into the image
RUN mkdir -p /app/journal && chown -R tradebrain:tradebrain /app/journal
USER tradebrain
VOLUME ["/app/journal"]
# SIGTERM → the loop finishes its tick, saves state and exits
STOPSIGNAL SIGTERM
CMD ["python", "-m", "tradebrain", "autopilot", "run"]
