# The USDA food table nutrition is worked out from (public domain). Built once, on the build machine itself,
# so the ARM image doesn't have to read the 54 MB download under emulation.
FROM --platform=$BUILDPLATFORM python:3.12-slim AS foods
COPY server/tools/build_foods.py /build_foods.py
RUN python /build_foods.py /foods.json.gz

FROM python:3.12-slim
ARG VERSION=dev

ENV DISHSTASH_VERSION=$VERSION \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DISHSTASH_DATA=/data \
    PUID=99 \
    PGID=100 \
    UPDATE_YTDLP=true

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY server/requirements.txt /app/requirements.txt
# mutagen comes along with yt-dlp for putting cover pictures into files, which isn't done here. It is under the GPL, which
# doesn't go with Dishstash's own licence, so the image is published without it.
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r /app/requirements.txt && pip uninstall -y mutagen && deno --version && python -c "import yt_dlp"

COPY server/app /app/app
# the web page shows what's new, the guide and the phone app's food pictures
COPY CHANGELOG.md /app/app/web/CHANGELOG.md
COPY wiki /app/app/web/guide
COPY app/assets/ingredients /app/app/web/pictures/ingredients
COPY app/assets/categories /app/app/web/pictures/categories
COPY app/assets/diets /app/app/web/pictures/diets
COPY --from=foods /foods.json.gz /app/data/foods.json.gz
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

VOLUME /data
EXPOSE 8484

HEALTHCHECK --interval=60s --timeout=10s --start-period=180s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8484/api/health', timeout=5)" || exit 1

ENTRYPOINT ["/entrypoint.sh"]
