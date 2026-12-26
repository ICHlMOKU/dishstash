<div align="center">

<img src="app/assets/icon.png" width="112" alt="Dishstash icon">

# Dishstash

### Every recipe you save from Instagram, TikTok and the web, in one place, on your own server.

<a href="https://github.com/ICHlMOKU/dishstash/releases/latest"><img src="https://img.shields.io/github/v/release/ICHlMOKU/dishstash?style=for-the-badge&label=version&color=E39B12" alt="Latest version"></a>
<a href="https://github.com/ICHlMOKU/dishstash/releases/latest"><img src="https://img.shields.io/badge/Android-Download_APK-3F6B1F?style=for-the-badge&logo=android&logoColor=white" alt="Download the Android app"></a>
<a href="https://github.com/ICHlMOKU/dishstash/pkgs/container/dishstash"><img src="https://img.shields.io/badge/Docker-ghcr.io-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker image"></a>
<a href="unraid/dishstash.xml"><img src="https://img.shields.io/badge/Unraid-template-F15A2C?style=for-the-badge&logo=unraid&logoColor=white" alt="Unraid template"></a>
<a href="https://github.com/ICHlMOKU/dishstash/wiki"><img src="https://img.shields.io/badge/Guide-wiki-16201C?style=for-the-badge&logo=bookstack&logoColor=white" alt="The guide"></a>

<img src="https://img.shields.io/badge/Flutter-02569B?style=flat-square&logo=flutter&logoColor=white" alt="Flutter">
<img src="https://img.shields.io/badge/Dart-0175C2?style=flat-square&logo=dart&logoColor=white" alt="Dart">
<img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
<img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
<img src="https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite">
<img src="https://img.shields.io/badge/Ollama-000000?style=flat-square&logo=ollama&logoColor=white" alt="Ollama">
<img src="https://img.shields.io/badge/Gemini-8E75B2?style=flat-square&logo=googlegemini&logoColor=white" alt="Google Gemini">
<img src="https://img.shields.io/badge/Claude-D97757?style=flat-square&logo=anthropic&logoColor=white" alt="Claude">
<img src="https://img.shields.io/badge/ChatGPT-10A37F?style=flat-square" alt="ChatGPT">

<br><br>

<a href="https://github.com/ICHlMOKU/dishstash/releases/latest"><img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/hero.png" width="100%" alt="Dishstash on a phone: groceries, the recipe list, a recipe, cooking mode and nutrition"></a>

</div>

**Dishstash is a self-hosted recipe app: an Android app plus a small server that runs in Docker on any machine you keep on (a Linux server, a NAS such as Unraid, TrueNAS, Synology or QNAP, a mini PC, or a Raspberry Pi with a 64-bit system). Share a post to it and it becomes a clean recipe with its video, nutrition and a one-tap grocery list. Your recipes, your server, no subscription.**

<div align="center">

[✨ Features](#-features) • [📸 Screens](#-screens) • [📥 Install](#-install) • [⚙️ Settings](#%EF%B8%8F-settings) • [🏗️ How it works](#%EF%B8%8F-how-it-works) • [📖 Guide](https://github.com/ICHlMOKU/dishstash/wiki)

</div>

> [!IMPORTANT]
> **To get the most out of Dishstash, switch on an AI.** It's what turns messy captions, spoken videos and scanned pages in any language into clean recipes, works out nutrition, sorts recipes by dish and diet, translates, and reads the steps aloud while you cook. Without one, Dishstash only reads recipe websites and tidy captions well.
>
> **It doesn't have to cost anything:**
> - **Google Gemini** has a free tier: a key from [Google AI Studio](https://aistudio.google.com/apikey), no payment, with a limit on how much you use it. On the free tier Google may use what you send to improve its products.
> - **ChatGPT** or **Claude**: the small, cheap models (GPT mini, Claude Haiku) read recipes really well, for a fraction of a cent each. You don't need the big ones.
> - **[Ollama](https://ollama.com)** runs on your own machine: free and private, if it's strong enough.
>
> Set it up in the app under Settings → Smart import ([which one to pick](https://github.com/ICHlMOKU/dishstash/wiki/Smart-import#which-one-to-pick)).

## ✨ Features

| Feature | What it does |
| --- | --- |
| 📲 **Save from anywhere** | In Instagram, TikTok, YouTube, Facebook, Pinterest or your browser, tap Share → Dishstash. Or paste a link or recipe text, scan a cookbook page with the camera or from photos, or write a recipe yourself. |
| 🎬 **Videos kept** | The post's video is saved on your server and plays at the top of the recipe. What's said in it is written down and read together with the caption. |
| ✨ **Smart import** | Ollama, Gemini, Claude or ChatGPT turn messy captions, spoken videos and scanned pages into clean recipes, in the post's own language. Use one or several: the top one is asked first and the next takes over if it fails. |
| 🌍 **Any language** | With an AI, any language. Without one, English, Persian, Spanish, French, German, Italian, Portuguese, Turkish and Arabic, with Persian and Arabic shown right to left. |
| ⚖️ **Your units** | Amounts as written, metric or US, switched right on the recipe page. Servings scale up and down. |
| 🥗 **Nutrition** | Calories, protein, carbs and fat per serving, from the USDA FoodData Central table built into the server (an AI weighs the ingredients). |
| 👩‍🍳 **Cooking mode** | One step at a time in big type, and the screen stays on. |
| ⏱️ **Timers** | A step that says how long gets a **Start 10 min** button, and **Set a timer** is there on every other one. Run several at once; they ring with the app closed too. |
| 🎙️ **Hands-free** | Steps are read aloud in a natural voice while the phone listens: say "next", "back", "repeat", "ingredients" or "timer ten minutes" at any moment, in English or Persian. |
| 🧊 **What can I cook?** | Type what's at home and see which of your recipes fit, and what's missing. |
| 🈯 **Translate** | Read a recipe in English, Persian or 16 other languages; the original stays. |
| ❤️ **Favourites and notes** | Favourites, how often you cooked it, and your own notes, seen only by you. |
| 📶 **Without internet** | Recipes and grocery lists open with no signal, and ticks are sent later. |
| 🏷️ **Categories by themselves** | Each recipe lands in its own kind: rice, kebabs, pizza, breads, sauces, cakes and more, all in the Folders tab. Move a recipe with a tap if it's in the wrong one. |
| 🥑 **Diets by themselves** | Carnivore, keto, low carb, high protein, Mediterranean, vegetarian, vegan, gluten free and dairy free, worked out from the ingredients. Combine them with a category: keto sauces, vegan breads. |
| 🗂️ **Folders** | Sort recipes into folders and share a folder with family: everyone can see and add to it. |
| 🛒 **Grocery lists** | A recipe's ingredients are sorted into shop aisles and merged with what's already there. Shared lists tick off together. |
| 📅 **Meal plan** | Plan breakfast, lunch, dinner and snacks for the week, then send the whole week to a grocery list. |
| 💸 **Make it cheaper** | The AI suggests cheaper ingredient swaps; switch each on or off and apply. |
| 🔗 **Share a recipe** | A link anyone can open; people with Dishstash can save it. |
| 👥 **People and limits** | Add family and friends. Per person: AI uses per day, storage, and whether they can use your AI. Anyone can use their own AI keys instead. |
| ☁️ **Cloud storage** | Keep videos and photos in Backblaze B2, Cloudflare R2, Google Drive, Dropbox or OneDrive instead of the server's disk, with a limit and a warning at 80%. Each person can also keep theirs in their own Google Drive, Dropbox or OneDrive. |
| 💾 **Backups** | The server backs itself up every night (to cloud storage too) and restores in one tap. Everyone can export their own recipes and import them anywhere. |
| 📋 **Logs** | What the server and the phone did, how long it took and why something failed, readable in the app, with keys and passwords always hidden. |
| 🔒 **Private by design** | Your server, your data. AI keys stay on the server, photos and videos open only with the server's grant, backups hold no secrets, and imports only reach the public internet. |

## 📸 Screens

### Save and find recipes
Share a post or paste a link; everything you saved, searchable, in your folders and sorted by dish and diet.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/01_recipes.png" width="32%" alt="The recipe list">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/02_add_recipe.png" width="32%" alt="Adding a recipe">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/06_folders.png" width="32%" alt="Folders">
</p>

### The recipe page
The video, times and servings; ingredients with pictures; nutrition per serving.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/03_recipe.png" width="32%" alt="A recipe">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/04_recipe_ingredients.png" width="32%" alt="Ingredients, in metric or US">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/04e_recipe_nutrition.png" width="32%" alt="Nutrition">
</p>

### Cook, plan and shop
One step at a time, a week of meals, and a list sorted by aisle.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/05_cooking_mode.png" width="32%" alt="Cooking mode">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/07_meal_plan.png" width="32%" alt="Meal plan">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/08_groceries.png" width="32%" alt="Groceries">
</p>

### Hands full, fridge half empty
Timers and hands-free in cooking mode, recipes for what's at home, and any recipe in your language.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/05b_cooking_timer.png" width="32%" alt="A timer running in cooking mode, with hands-free on">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/19_what_can_i_cook.png" width="32%" alt="What can I cook">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/04i_recipe_translated.png" width="32%" alt="A recipe translated to Persian">
</p>

### Any language, day or night
Recipes keep their own language, right to left included; the app follows the phone's dark mode.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/04c_recipe_persian.png" width="32%" alt="A Persian recipe">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/09_recipes_dark.png" width="32%" alt="The recipe list in dark mode">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/10_recipe_dark.png" width="32%" alt="A recipe in dark mode">
</p>

### Your AIs and your server
Choose and order the AIs; manage people, cloud storage and backups from the phone.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/11_smart_import.png" width="24%" alt="Smart import">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/13_people.png" width="24%" alt="People">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/14b_storage_connected.png" width="24%" alt="Cloud storage">
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/16_backups.png" width="24%" alt="Backups">
</p>

<sub>These pictures are drawn by every build, with sample recipes, so they always show the app as it is now.</sub>

## 📥 Install

### 📱 The app (Android)

1. On your phone, open the [Releases page](https://github.com/ICHlMOKU/dishstash/releases/latest), download `Dishstash-<version>.apk` and tap it. Android asks once to allow installing from your browser.
2. Open Dishstash, type your server's address and tap **Test**, then **Connect**.
3. On a new server, make the first account: it becomes the admin. The app asks for the server's **setup code** (below).
4. Switch on an AI: Settings → **Smart import**. A free Google Gemini key is the quickest way to start.

> [!NOTE]
> From 1.10.0 the app is signed with its own release key. Coming from an older version, uninstall it once and install the new one; your recipes are on the server and come straight back.

### 🐳 The server (Docker)

The image is `ghcr.io/ichlmoku/dishstash:latest`, for 64-bit Intel/AMD (`amd64`) and 64-bit ARM (`arm64`).

**Docker Compose:** copy [`docker-compose.yml`](docker-compose.yml) to your server, change the two folders on the left of each `volumes` line, then:

```sh
docker compose up -d
```

**docker run:**

```sh
docker run -d --name dishstash --restart unless-stopped \
  -p 8484:8484 \
  -e PUID=1000 -e PGID=1000 -e TZ=Australia/Brisbane \
  -v /srv/dishstash/data:/data \
  -v /srv/dishstash/videos:/videos \
  ghcr.io/ichlmoku/dishstash:latest
```

**Unraid:** use the template in [`unraid/dishstash.xml`](unraid/dishstash.xml). `PUID` 99 and `PGID` 100 are already set; put `/videos` on a share on the array so videos don't fill the cache.

**The setup code:** a new server makes one at its first start, so the first account (the admin) is yours and not whoever reaches the server first. Find it in the server's log (`docker logs dishstash`, or the log icon on Unraid) or in `setup-code.txt` in the `/data` folder.

**Away from home:** give the server a web address with a Cloudflare Tunnel or a reverse proxy (Nginx Proxy Manager, Caddy, Traefik, SWAG) to port 8484 with https. The app only uses plain http for addresses on your home network.

## ⚙️ Settings

| Setting | What it's for |
| --- | --- |
| Port `8484` | The app connects here. |
| `/data` | Recipes, photos, settings and backups. **Back this folder up.** |
| `/videos` | Saved videos. They add up over time, so pick a disk with room. Without it, videos go inside `/data`. |
| `PUID`, `PGID` | Who owns the files. Defaults `99`/`100` (Unraid's `nobody:users`); on most Linux machines `1000`/`1000`. |
| `TZ` | Your time zone, for the meal plan's days and the nightly backup. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional: Ollama for smart import, such as `http://192.168.1.20:11434` and `gemma3:4b`. All the AIs can be set up in the app instead (Settings → Smart import). |
| `UPDATE_YTDLP` | Updates the video downloader on every start so Instagram, TikTok, YouTube and Facebook keep working. Default `true`. |
| `DISHSTASH_SETUP_CODE` | Optional: your own setup code for the first account. Empty: the server makes one. |
| `TRUSTED_PROXIES` | Optional: which proxies may say who is really connecting, for sign-in limits. Default: this machine and the local network, which covers Cloudflare's tunnel and Nginx Proxy Manager. |
| `DISHSTASH_AUTO_BACKUP` | `false` turns the nightly backup off. Default on. |

Check it's running: `http://<your-server>:8484/api/health` answers with `"app":"dishstash"` and its version. Never expose Ollama to the internet; only the Dishstash server talks to it.

## 🏗️ How it works

<p align="center">
<img src="docs/how-it-works.png" width="560" alt="The app on your phone talks to your Dishstash server. The server fetches recipes from Instagram, TikTok, YouTube, Facebook, Pinterest and websites, asks the AI you switched on (Ollama, Gemini, ChatGPT or Claude), and keeps videos and photos on its own disk or in Backblaze B2, Cloudflare R2, other S3 storage, Google Drive, Dropbox or OneDrive.">
</p>

1. **You share a post.** The app sends the link to your server, which fetches the post, its photo and its video (with yt-dlp for social sites) and writes down what's said in the video.
2. **Your AI reads it** into a recipe: title, times, ingredients, steps. Without an AI, simpler rules read recipe websites and tidy captions.
3. **Your server keeps it.** Recipes, folders, lists and settings are in one SQLite database in `/data`. Videos and photos are on the server's disk or in the cloud storage you connected, and then the app plays them from there through links that stop working after a few hours.
4. **Your phone keeps a copy** of the recipes and lists, so they open without a connection.

AI keys and sign-ins stay on the server; the app shows only the last four characters of a key. Hands-free listening is done by the phone's own speech recognition, never by the server.

**In this repository:** `server/` is the server (Python, FastAPI, SQLite) with its tests in `server/tests`; `app/` is the Flutter app for Android; `Dockerfile` and `docker/` build the server's container; `docker-compose.yml` and `unraid/dishstash.xml` run it; `CHANGELOG.md` says what changed in each version, and the app shows it under About → What's new; `docs/` holds the picture above; `LICENSE.md` says what you may do with all of it; `wiki/` is the guide, published to the [wiki](https://github.com/ICHlMOKU/dishstash/wiki) on every change; `.github/workflows/` builds the server image and the Android app on every change.

## 🧑‍🍳 Made by

<a href="https://github.com/ICHlMOKU"><img src="https://github.com/ICHlMOKU.png?size=120" width="72" alt="Armin (ICHlMOKU)"></a>

**Armin ([ICHlMOKU](https://github.com/ICHlMOKU))**: design, app and server. Found a problem or have an idea? [Open an issue](https://github.com/ICHlMOKU/dishstash/issues/new); a log from Settings → Logs helps.

**Credits:** nutrition data from USDA FoodData Central (public domain); ingredient pictures from Microsoft's Fluent Emoji (MIT licence); fonts Plus Jakarta Sans, Bricolage Grotesque and Vazirmatn (SIL Open Font License).

## 📄 Licence

Copyright 2026 Armin (ICHlMOKU). Dishstash is under the [PolyForm Noncommercial License 1.0.0](LICENSE.md): use it at home, share it and change it for anything that isn't commercial, and keep the copyright notice with it. **Selling it, or an app or service made from it, isn't allowed.** For a commercial licence, [ask](https://github.com/ICHlMOKU/dishstash/issues/new).

The parts made by others (the credits above, and the open-source libraries and programs Dishstash is built with) keep their own licences. This summary doesn't replace the licence's own text.

## ⚖️ Good to know

1. Dishstash keeps copies of recipes and their videos for your own cooking. They belong to the people who made them: keep them private, and credit the creator when you share one (every recipe keeps its link back to the original post).
2. Saving from Instagram, TikTok and Facebook can use your own sign-in there. Follow those sites' terms.
3. Dishstash isn't connected to or endorsed by Instagram, TikTok, Meta, YouTube, Google, Anthropic or OpenAI. Their names belong to their owners.

<div align="center">
<br>
<sub>Made with ❤️ and saffron by <a href="https://github.com/ICHlMOKU">Armin (ICHlMOKU)</a></sub>
</div>
