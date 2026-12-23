# The miner without a window, see docs/docker.md
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TDM_DATA_DIR=/data

WORKDIR /app
COPY requirements.txt .
# everything else is only needed for the window and the tray icon
RUN grep -E '^(aiohttp|truststore)' requirements.txt > headless.txt \
    && pip install --no-cache-dir -r headless.txt

COPY *.py ./
COPY lang ./lang

# the same ID as the first user of most Linux systems, who has to own the mounted folder
RUN useradd --uid 1000 --no-create-home miner && mkdir /data && chown miner /data
USER miner
VOLUME /data

ENTRYPOINT ["python", "main.py", "--headless"]
