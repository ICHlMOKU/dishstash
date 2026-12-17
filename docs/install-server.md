# Install the server

The server is one Docker image, `ghcr.io/ichlmoku/dishstash:latest`, for 64-bit Intel/AMD and 64-bit ARM (a Raspberry Pi with a 64-bit system works). It needs about 1 GB of disk for itself, plus room for your videos.

## Docker Compose

1. Copy [`docker-compose.yml`](../docker-compose.yml) to a folder on your server.
2. Change the two folders on the left of the `volumes` lines if you want them somewhere else, and set `PUID`/`PGID` to your user (run `id` to see them) and `TZ` to your time zone.
3. Start it:

   ```sh
   docker compose up -d
   ```

## docker run

```sh
docker run -d --name dishstash --restart unless-stopped \
  -p 8484:8484 \
  -e PUID=1000 -e PGID=1000 -e TZ=Australia/Brisbane \
  -v /srv/dishstash/data:/data \
  -v /srv/dishstash/videos:/videos \
  ghcr.io/ichlmoku/dishstash:latest
```

## Unraid

Use the template in [`unraid/dishstash.xml`](../unraid/dishstash.xml): in the Docker tab, add a container from it, check the paths, and apply. Put `/videos` on a share on the array so videos don't fill the cache. `PUID` 99 and `PGID` 100 (Unraid's `nobody:users`) are already set.

## The settings

| Setting | What it's for |
| --- | --- |
| Port `8484` | The app connects here. |
| `/data` | Recipes, photos and settings. **Back this folder up.** |
| `/videos` | Saved videos. Without it, videos go inside `/data`. |
| `PUID`, `PGID` | Who owns the files. Defaults `99`/`100`; on most Linux machines `1000`/`1000`. |
| `TZ` | Your time zone, for the meal plan's days. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional. Ollama can also be set up in the app (see [Smart import](smart-import.md)). |
| `UPDATE_YTDLP` | Updates the video downloader on every start so Instagram, TikTok and Facebook keep working. Default `true`. |

Check it's running: open `http://<your-server>:8484/api/health` in a browser. It answers with `"app":"dishstash"` and its version.

## Using the app away from home

At home the app can use the server's local address, like `192.168.1.20:8484`. To use it anywhere, give the server a web address:

- **Cloudflare Tunnel** (no open ports): point a hostname such as `recipes.yourdomain.com` at `http://<server>:8484`.
- **Reverse proxy** (Nginx Proxy Manager, Caddy, Traefik, SWAG): forward your domain to port 8484 with HTTPS.

Then use the domain in the app. Never expose Ollama to the internet; only the Dishstash server talks to it.

## Updating

- **Compose:** `docker compose pull && docker compose up -d`
- **docker run:** `docker pull ghcr.io/ichlmoku/dishstash:latest`, then remove and start the container again with the same command.
- **Unraid:** Docker tab → the Dishstash icon → Update (or "Check for updates").

Your data stays in `/data` and `/videos` through updates. The app's version and the server's version move together; see the [CHANGELOG](../CHANGELOG.md).
