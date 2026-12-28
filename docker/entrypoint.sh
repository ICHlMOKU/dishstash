#!/bin/sh
set -e

# Instagram and TikTok change often; a fresh yt-dlp keeps imports working.
if [ "$UPDATE_YTDLP" = "true" ]; then
    # ready-made packages only: nothing that is downloaded runs while it's being installed
    # with its extras, so curl-cffi (TikTok's browser look) and deno (YouTube) stay versions the new yt-dlp supports
    # never older than what is here: pip would take an old one when a new one has a part that isn't ready-made
    here="$(python -c 'import yt_dlp; print(yt_dlp.version.__version__)' 2>/dev/null || echo 2026.12.12)"
    timeout 120 pip install --no-cache-dir --quiet --only-binary :all: --upgrade "yt-dlp[default,curl-cffi,deno]>=$here" >/dev/null 2>&1 || echo "Couldn't update yt-dlp; using the built-in version."
    # it brings mutagen along, which isn't used here and whose licence doesn't go with Dishstash's (see the Dockerfile)
    pip uninstall -y mutagen >/dev/null 2>&1 || true
fi

# only what belongs to someone else is changed, so a big collection doesn't slow every start down
own() {
    find "$@" \( ! -user "$PUID" -o ! -group "$PGID" \) -exec chown -h "$PUID:$PGID" {} + || echo "Some files in $1 couldn't be given to $PUID:$PGID."
}

mkdir -p /data/images
own /data

# The image has no /videos folder, so one here means the template mapped it (to the array on Unraid):
# keep the saved videos there instead of in /data, which usually sits on the cache.
if [ -d /videos ]; then
    export DISHSTASH_VIDEOS=/videos
    own /videos -maxdepth 1
fi

# Forwarded addresses (who is really signing in) are believed only from a proxy on this machine or the local
# network, such as Cloudflare's tunnel or Nginx Proxy Manager. Set TRUSTED_PROXIES to change that.
TRUSTED_PROXIES="${TRUSTED_PROXIES:-127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7}"

exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups \
    env HOME=/data DISHSTASH_VIDEOS="${DISHSTASH_VIDEOS:-}" python -m uvicorn app.main:app \
    --host 0.0.0.0 --port 8484 --proxy-headers --forwarded-allow-ips="$TRUSTED_PROXIES"
