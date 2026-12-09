# TradeBrain autopilot + control server. Pure stdlib Python: no pip install needed.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 TZ=Asia/Kolkata
WORKDIR /app
COPY tradebrain/ tradebrain/
COPY brain/ brain/
COPY docs/data/ docs/data/
# journal/ (state, tokens, trades) and brain/config.local.json are mounted as volumes: never baked into the image
VOLUME ["/app/journal"]
CMD ["python", "-m", "tradebrain", "autopilot", "run"]
