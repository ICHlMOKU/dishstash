#!/bin/sh
set -e

# Instagram and TikTok change often; a fresh yt-dlp keeps imports working.
if [ "$UPDATE_YTDLP" = "true" ]; then
    timeout 120 pip install --no-cache-dir --quiet --upgrade yt-dlp >/dev/null 2>&1 || echo "Couldn't update yt-dlp; using the built-in version."
fi

mkdir -p /data/images
chown -R "$PUID:$PGID" /data

# The image has no /videos folder, so one here means the template mapped it (to the array on Unraid):
# keep the saved videos there instead of in /data, which usually sits on the cache.
if [ -d /videos ]; then
    export DISHSTASH_VIDEOS=/videos
    chown "$PUID:$PGID" /videos
fi

exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups \
    env HOME=/data DISHSTASH_VIDEOS="${DISHSTASH_VIDEOS:-}" python -m uvicorn app.main:app \
    --host 0.0.0.0 --port 8484 --proxy-headers --forwarded-allow-ips="*"
