The server is one Docker image, `ghcr.io/ichlmoku/dishstash:latest`, for 64-bit Intel/AMD and 64-bit ARM (a Raspberry Pi with a 64-bit system works). It needs about 1 GB of disk for itself, plus room for your videos.

## Docker Compose

1. Copy [`docker-compose.yml`](https://github.com/ICHlMOKU/dishstash/blob/main/docker-compose.yml) to a folder on your server.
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

Use the template in [`unraid/dishstash.xml`](https://github.com/ICHlMOKU/dishstash/blob/main/unraid/dishstash.xml): in the Docker tab, add a container from it, check the paths, and apply. Put `/videos` on a share on the array so videos don't fill the cache. `PUID` 99 and `PGID` 100 (Unraid's `nobody:users`) are already set.

## The settings

| Setting | What it's for |
| --- | --- |
| Port `8484` | The app connects here. |
| `/data` | Recipes, photos, settings, backups, logs and the steps read aloud. **Back this folder up.** |
| `/videos` | Saved videos. Without it, videos go inside `/data`. |
| `PUID`, `PGID` | Who owns the files. Defaults `99`/`100`; on most Linux machines `1000`/`1000`. |
| `TZ` | Your time zone, for the meal plan's days, the daily AI limits and the nightly backup. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional. Ollama can also be set up in the app (see [Smart import](Smart-import)). |
| `UPDATE_YTDLP` | Updates the video downloader on every start so Instagram, TikTok, YouTube and Facebook keep working. Default `true`. |
| `DISHSTASH_AUTO_BACKUP` | `false` turns the nightly [backup](Backups) off. Default on. |
| `DISHSTASH_UPDATE_CHECK` | `false` stops the server from asking GitHub whether there is a newer Dishstash. It asks at most every six hours, only for the admin (their app or web page), or when they tap **Check for updates**. Default on. |
| `DISHSTASH_SETUP_CODE` | Optional. The code the app asks for when it makes the first account. Empty: the server makes one (below). |
| `TRUSTED_PROXIES` | Optional. Which proxies may say who is really connecting, for sign-in limits. Default: this machine and the local network (`127.0.0.1`, `::1`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7`), which covers Cloudflare's tunnel and Nginx Proxy Manager. |
| `TRANSCRIBE_VIDEOS` | `false` stops the server from writing down what's said in videos. Default `true`. |
| `LISTEN_WITH` | `ai` lets Google Gemini listen to videos instead of the server, until it's picked in Smart import. Default `server`. |
| `WHISPER_MODEL` | How well the server listens: `tiny`, `base`, `small` or `medium`. Bigger is better and slower. Default `small`. |

Check it's running: open `http://<your-server>:8484/api/health` in a browser. It answers with `"app":"dishstash"` and its version.

## The setup code

A new server has no accounts, and the first account becomes the admin. So that it's you and not whoever reaches the server first, the server makes a **setup code** at its first start. The app asks for it when it makes the first account. Find it in the server's log (Unraid: the Dishstash container's log icon; Compose: `docker logs dishstash`), in a line starting "This server has no accounts yet", or in `setup-code.txt` in the `/data` folder. Once the admin exists, the code is gone.

## Using the app away from home

At home the app can use the server's local address, like `192.168.1.20:8484`. To use it anywhere, give the server a web address:

- **Cloudflare Tunnel** (no open ports): point a hostname such as `recipes.yourdomain.com` at `http://<server>:8484`.
- **Reverse proxy** (Nginx Proxy Manager, Caddy, Traefik, SWAG): forward your domain to port 8484 with HTTPS.

Then use the domain in the app: away from home always with https. The app only allows plain `http://` for addresses on your home network, and shows a warning when it does. If only a tunnel or proxy on the same machine should reach the server, publish the port as `127.0.0.1:8484:8484`. Never expose Ollama to the internet; only the Dishstash server talks to it.

**What the server opens for imports:** recipe pages, their photos and videos only from public internet addresses, never the server's own machine or your home network (a link to `192.168.…` is refused), checked at every redirect, with size and time limits.

## Updating

- **Compose:** `docker compose pull && docker compose up -d`
- **docker run:** `docker pull ghcr.io/ichlmoku/dishstash:latest`, then remove and start the container again with the same command.
- **Unraid:** Docker tab → the Dishstash icon → Update (or "Check for updates").

Your data stays in `/data` and `/videos` through updates. Always update the server first: the app then [offers the same version](Install-the-app#update-the-app) by itself. When there is a newer version than your server has, the admin sees **Server update available** on the first page, in the app and on the web page, and gets a notification on the phone, about half an hour after it came out. See the [CHANGELOG](https://github.com/ICHlMOKU/dishstash/blob/main/CHANGELOG.md) for what changed.
