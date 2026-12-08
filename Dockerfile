# Credit to anthelinux for the updated file (https://github.com/Puyodead1/udemy-downloader/issues/256#issuecomment-2536394478)
# Use an official Python runtime as a parent image
FROM python:3.12-slim-bookworm

# Set the working directory in the container to /app
WORKDIR /app

# Install necessary packages
RUN apt-get update && apt-get install -y \
    curl \
    wget \
    aria2 \
    unzip \
    xz-utils \
    && rm -rf /var/lib/apt/lists/*

# Install FFmpeg from johnvansickle's builds (always latest stable version).
# TARGETARCH is set by the builder (amd64, arm64, ...); if it isn't, fall back to the image's own architecture.
ARG TARGETARCH
RUN arch="${TARGETARCH:-$(dpkg --print-architecture)}" && \
    case "$arch" in \
        amd64|arm64) ;; \
        *) echo "Unsupported architecture for static FFmpeg build: $arch" >&2; exit 1 ;; \
    esac && \
    wget -q "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-${arch}-static.tar.xz" && \
    tar xf "ffmpeg-release-${arch}-static.tar.xz" && \
    mv ffmpeg-*-"${arch}"-static/ffmpeg /usr/local/bin/ && \
    mv ffmpeg-*-"${arch}"-static/ffprobe /usr/local/bin/ && \
    rm -rf ffmpeg-*-"${arch}"-static* && \
    chmod +x /usr/local/bin/ffmpeg /usr/local/bin/ffprobe

# Install Python application dependencies before copying the source, so this
# layer stays cached when only the code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Run as an unprivileged user. The uid and gid are fixed at 1000 so that host
# folders owned by a default Linux user stay writable when they are mounted.
# /app is writable because the program keeps its logs, saved courses and
# device files next to itself.
RUN groupadd --gid 1000 appuser && \
    useradd --uid 1000 --gid appuser --home-dir /app --no-create-home --shell /usr/sbin/nologin appuser && \
    chown appuser:appuser /app

# Copy the current directory contents into the container at /app
COPY --chown=appuser:appuser . /app

USER appuser

ENTRYPOINT ["python", "-m", "udemy_downloader"]
