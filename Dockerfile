FROM python:3.12-slim

# FFmpeg is required by yt-dlp for merging video+audio streams and MP3 export.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first so this layer is cached across code changes.
COPY bot/requirements.txt bot/requirements.txt
RUN pip install --no-cache-dir -r bot/requirements.txt

COPY bot/ bot/

# Run as an unprivileged user. The writable dirs are created and chowned
# here so bind-mounted volumes inherit a usable owner.
RUN useradd -m -u 1000 botuser \
    && mkdir -p /app/data /app/downloads /app/logs \
    && chown -R botuser:botuser /app

USER botuser

# Unbuffered output so `docker logs` streams in real time.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8080

CMD ["python", "-m", "bot.main"]
