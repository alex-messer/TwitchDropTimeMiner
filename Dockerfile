# Twitch Drops Miner - headless container image (fork-only, see docs/DOCKER.md)
#
# Multi-stage build on the slim Python image.
#
# Persistent state (cookies.jar, settings.json, lock.file, cache/) lives in the
# named volume mounted at /data. The app resolves those files relative to its
# own directory (/app), so they are symlinked from /app into /data. Nothing
# stateful is baked into the image (see .dockerignore).

# ---------------------------------------------------------------------------
# Stage 1: install Python dependencies
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
COPY requirements.txt .
# PyGObject (GTK system tray) is linux-only by marker, so pip would still try to
# install it inside the container. It is useless without a display, so strip it.
# pywin32 is already excluded by its sys_platform == "win32" marker.
RUN grep -v '^PyGObject' requirements.txt > requirements-docker.txt \
    && pip install --prefix=/install -r requirements-docker.txt

# ---------------------------------------------------------------------------
# Stage 2: runtime
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

# gui.py imports tkinter at module level, and main.py imports gui for the
# headless stdout helper. So tkinter must be importable even though no window
# is ever created in --headless mode. The slim image ships _tkinter but not the
# Tcl/Tk shared library, hence libtk8.6. Removing this import from the headless
# path is a possible future optimisation and is out of scope here.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libtk8.6 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY --from=builder /install /usr/local

WORKDIR /app
COPY *.py ./
COPY lang/ ./lang/
COPY icons/ ./icons/

# Non-root user; /data is the persistent volume mount point.
RUN useradd --uid 10001 --no-create-home --home-dir /app --shell /usr/sbin/nologin tdm \
    && mkdir -p /data/cache \
    && ln -s /data/cookies.jar /app/cookies.jar \
    && ln -s /data/settings.json /app/settings.json \
    && ln -s /data/lock.file /app/lock.file \
    && ln -s /data/cache /app/cache \
    && chown -R tdm:tdm /data /app

VOLUME ["/data"]
USER tdm

ENTRYPOINT ["python", "main.py", "--headless"]
