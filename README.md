# Dishstash

Save recipes from Instagram, TikTok, YouTube and any website to your own server, and cook from them on your phone. Dishstash is a self-hosted recipe app: an Android app plus a small server that runs in Docker (made for Unraid), with optional local AI through Ollama.

## What it does

- **Save recipes from anywhere.** In Instagram, TikTok, YouTube, Pinterest, Facebook or Chrome, tap Share → Dishstash. Or paste a link or recipe text, scan a cookbook page with the camera or from photos, or write a recipe yourself.
- **Videos.** The post's video is saved on your server and plays in the app, and what's said in it is written down and read together with the caption.
- **Smart import.** With Ollama on your server, messy captions, spoken videos, pasted text and scanned pages become clean recipes, in the post's own language. Posts with several parts (a sauce and a filling, two kinds of kebab) are read part by part, so none is left out.
- **Recipe page.** Photo, video, times, servings you can scale up or down, ingredients you can tick for your grocery list, the method, nutrition when the website gives it, notes, and a link back to the original.
- **Cooking mode.** One step at a time in big type; the screen stays on.
- **Folders.** Sort recipes into folders and share a folder with family: everyone can see and add to it.
- **Grocery lists.** Add a recipe's ingredients and they're sorted into shop aisles and merged with what's already there. Share a list so everyone in the house ticks things off together.
- **Meal plan.** Plan breakfast, lunch, dinner and snacks for the week, then send the whole week to a grocery list.
- **Make it cheaper.** Ollama suggests cheaper ingredient swaps; switch each on or off and apply.
- **Share a recipe.** Sends a link to a page anyone can open; people with Dishstash can save it.
- **People.** The first account is the admin. Add people in Settings, or they join by tapping an invite to a shared folder or list.
- **Instagram and TikTok sign-in.** For posts that need it, sign in once in Settings → Smart import on Instagram's or TikTok's own page; the server then downloads those videos as you.

## Install the server

The image is `ghcr.io/ichlmoku/dishstash:latest`. On Unraid, use the template in `unraid/dishstash.xml`.

| Setting | What it's for |
| --- | --- |
| Port 8484 | The app connects here. Put it behind a reverse proxy or tunnel to use the app away from home. |
| `/data` | Recipes, photos and settings (for example `/mnt/user/appdata/dishstash`). |
| `/videos` | Saved videos. They add up, so choose where they go: a share on the array keeps your cache free. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional smart import, for example `http://192.168.1.20:11434` and `gemma3:4b`. Can also be set in the app. |
| `UPDATE_YTDLP` | Updates yt-dlp on start so Instagram and TikTok keep working (default on). |

Ollama does not need to be reachable from the internet: only the server talks to it.

## Install the app

Download the newest `Dishstash-<version>.apk` from the [Releases page](https://github.com/ICHlMOKU/dishstash/releases/latest) on your Android phone and tap it to install. Open it, enter your server's address, and create the first account.

## In this repository

- `server/`: the server (Python, FastAPI, SQLite). `server/tests` checks it.
- `app/`: the Flutter app for Android.
- `Dockerfile`, `docker/`: how the server's container is built.
- `unraid/dishstash.xml`: the Unraid container template.
- `.github/workflows/`: builds the server image and the Android app.
