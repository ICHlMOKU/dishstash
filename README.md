# Dishstash

Save recipes from Instagram, TikTok, YouTube and any website to your own server, and cook from them on your phone. Dishstash is a self-hosted recipe app: an Android app plus a small server that runs in Docker on any machine you keep on: a Linux server, a NAS (Unraid, TrueNAS, Synology, QNAP), a mini PC or a Raspberry Pi with a 64-bit system. Local AI through Ollama is optional.

> **Dishstash works best with an AI switched on.** Without one, it reads recipe websites and well-laid-out captions. With one, it also reads messy captions, recipes that are only spoken in the video, pasted text and scanned pages in any language, works out nutrition and finds cheaper swaps. Use free local [Ollama](https://ollama.com) on your own machine, or your own Google Gemini, ChatGPT or Claude key; set it up in the app under Settings → Smart import ([how](https://github.com/ICHlMOKU/dishstash/wiki/Smart-import)).

## What it does

- **Save recipes from anywhere.** In Instagram, TikTok, YouTube, Pinterest, Facebook or Chrome, tap Share → Dishstash. Or paste a link or recipe text, scan a cookbook page with the camera or from photos, or write a recipe yourself.
- **Videos.** The post's video is saved on your server and plays in the app, and what's said in it is written down and read together with the caption.
- **Smart import.** With an AI, messy captions, spoken videos, pasted text and scanned pages become clean recipes, in the post's own language. Use Ollama on your own server, Google Gemini, Claude or ChatGPT, one or several: each has its own switch, the top one is asked first and the next takes over if it fails. Posts with several parts (a sauce and a filling, two kinds of kebab) are read part by part, so none is left out.
- **Nutrition.** Calories, protein, carbs and fat per serving. The AI names and weighs each ingredient; the numbers come from the USDA FoodData Central table built into the server.
- **Recipe page.** Photo, video, times, servings you can scale up or down, ingredients with pictures that you can tick for your grocery list, the method, nutrition when the website gives it, notes, and a link back to the original.
- **Cooking mode.** One step at a time in big type; the screen stays on.
- **Folders.** Sort recipes into folders and share a folder with family: everyone can see and add to it.
- **Grocery lists.** Add a recipe's ingredients and they're sorted into shop aisles and merged with what's already there. Share a list so everyone in the house ticks things off together.
- **Meal plan.** Plan breakfast, lunch, dinner and snacks for the week, then send the whole week to a grocery list.
- **Make it cheaper.** The AI suggests cheaper ingredient swaps; switch each on or off and apply.
- **Share a recipe.** Sends a link to a page anyone can open; people with Dishstash can save it.
- **People.** The first account is the admin. Add people in Settings, or they join by tapping an invite to a shared folder or list.
- **Instagram, TikTok and Facebook sign-in.** For posts that need it, sign in once in Settings → Smart import on the site's own page; the server then downloads those videos as you.

**The full guide, step by step: [the wiki](https://github.com/ICHlMOKU/dishstash/wiki).**

## Install the server

The image is `ghcr.io/ichlmoku/dishstash:latest`, for 64-bit Intel/AMD (`amd64`) and 64-bit ARM (`arm64`).

### Docker Compose

Copy [`docker-compose.yml`](docker-compose.yml) to your server, change the two folders on the left of each `volumes` line, then:

```sh
docker compose up -d
```

### docker run

```sh
docker run -d --name dishstash --restart unless-stopped \
  -p 8484:8484 \
  -e PUID=1000 -e PGID=1000 -e TZ=Australia/Brisbane \
  -v /srv/dishstash/data:/data \
  -v /srv/dishstash/videos:/videos \
  ghcr.io/ichlmoku/dishstash:latest
```

### Unraid

Use the template in [`unraid/dishstash.xml`](unraid/dishstash.xml), or make a new container with the settings below. A listing in Community Applications is planned.

### Settings

| Setting | What it's for |
| --- | --- |
| Port `8484` | The app connects here. Put it behind a reverse proxy or a tunnel to use the app away from home. |
| `/data` | Recipes, photos and settings. Back this folder up. |
| `/videos` | Saved videos. They add up over time, so pick a disk with room (on Unraid, a share on the array keeps the cache free). Without it, videos go inside `/data`. |
| `PUID`, `PGID` | The user and group that own the files. Defaults are `99`/`100` (Unraid's `nobody:users`); on most Linux systems use your own, often `1000`/`1000`. |
| `TZ` | Your time zone, for the meal plan's days. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional: Ollama for smart import, for example `http://192.168.1.20:11434` and `gemma3:4b`. Ollama, Gemini, Claude and ChatGPT can all be set up in the app instead (Settings → Smart import); their keys stay on the server. |
| `UPDATE_YTDLP` | Updates yt-dlp on start so Instagram, TikTok and Facebook keep working (default `true`). |

Ollama does not need to be reachable from the internet: only the server talks to it.

Credits: nutrition data from USDA FoodData Central (public domain); ingredient pictures from Microsoft's Fluent Emoji (MIT licence).

## Install the app

Download the newest `Dishstash-<version>.apk` from the [Releases page](https://github.com/ICHlMOKU/dishstash/releases/latest) on your Android phone and tap it to install. Open it, enter your server's address, and create the first account.

## In this repository

- `server/`: the server (Python, FastAPI, SQLite). `server/tests` checks it.
- `app/`: the Flutter app for Android.
- `Dockerfile`, `docker/`: how the server's container is built.
- `docker-compose.yml`: a ready Compose file for any Docker host.
- `unraid/dishstash.xml`: the Unraid container template.
- `CHANGELOG.md`: what changed in each version.
- `.github/workflows/`: builds the server image and the Android app.
