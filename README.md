<div align="center">

<img src="app/assets/icon.png" width="112" alt="Dishstash icon">

# Dishstash

### Every recipe you save from Instagram, TikTok and the web, in one place, on your own server.

<a href="https://github.com/ICHlMOKU/dishstash/releases/latest"><img src="https://img.shields.io/badge/version-v1.50.0-E39B12?style=for-the-badge" alt="Latest version"></a>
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

<a href="https://github.com/ICHlMOKU/dishstash/releases/latest"><img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/hero.png" width="100%" alt="Dishstash on a phone: every recipe you love, in one place, on your own server"></a>

</div>

**Dishstash is a self-hosted recipe app: an Android app and a web page for every other device, plus a small server that runs in Docker on any machine you keep on (a Linux server, a NAS such as Unraid, TrueNAS, Synology or QNAP, a mini PC, or a Raspberry Pi with a 64-bit system). Share a post to it and it becomes a clean recipe with its video, nutrition and a one-tap grocery list. Your recipes, your server, no subscription.**

**🌍 Found a great recipe in a language you can't read?** Save it anyway. One tap turns the ingredients and steps into yours, and the video gets subtitles, in any of 18 languages. The original stays too.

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
| 🌍 **Read it in your language** | A German döner, an Italian ragù, a Korean stew: a switch on every recipe, such as **Deutsch \| English \| More**, turns its ingredients, steps and notes into any of 18 languages. The original stays, and servings, units, groceries and hands-free cooking follow the language you read. |
| 💬 **Subtitles for every video** | Tap **Subtitles** and read what's said in the video in any of 18 languages, in time with the picture. |
| 💻 **In the browser too** | The whole app on a computer, tablet or iPhone, settings included. Open your server's address, and add it to the home screen: it opens without internet and timers ring with it closed. |
| 🔎 **"Link in bio"? Found** | When a video only says the recipe is on the creator's website, Dishstash goes there, finds the dish and takes the full recipe, with the video. |
| 💬 **"Comment KEBAB for the recipe"** | The video is saved and waits. Paste the message they send you, or screenshots of it, and Dishstash sorts it into ingredients and steps under that same video. |
| 🎬 **Videos kept** | The post's video is saved on your server and plays at the top of the recipe. What's said in it is written down and read together with the caption. |
| ✨ **Smart import** | Ollama, Gemini, Claude or ChatGPT turn messy captions, videos (what's said and the words on the screen) and scanned pages into clean recipes, in the post's own language. Use one or several: the top one is asked first and the next takes over if it fails. |
| 🈯 **Saves from any language** | With an AI, any language. Without one, English, Spanish, French, German, Italian, Portuguese, Turkish and a few more. |
| ⚖️ **Your units** | Amounts as written, metric or US, switched right on the recipe page. Servings scale up and down. |
| 🥗 **Nutrition** | Calories, protein, carbs and fat per serving, from the USDA FoodData Central table built into the server (an AI weighs the ingredients). |
| 🎯 **Your day and week** | The meal plan adds up calories, protein and net carbs, and says what's left of your own target. |
| 👩‍🍳 **Cooking mode** | One step at a time in big type, and the screen stays on. |
| ⏱️ **Timers** | A step that says how long gets a **Start 10 min** button, and **Set a timer** is there on every other one. Run several at once; they ring with the app closed too. |
| ⌚ **On your watch** | The step you're at, a **Next** button and the timers on your wrist, with any Wear OS watch and nothing to install on it. |
| 🎙️ **Hands-free** | Steps are read aloud in a natural voice while the phone listens: say "next", "back", "repeat", "ingredients" or "timer ten minutes" at any moment. |
| 💬 **Ask while you cook** | "Can I use yogurt instead?" "How do I know it's done?" Tap **Ask**, or just say it: your AI answers with the recipe, your amounts and the step in front of it, and reads the answer aloud. |
| 🧊 **What can I cook?** | Type what's at home and see which of your recipes fit, and what's missing. |
| 🥬 **Use it before it goes off** | Give a food its date. Recipes that use it come first, and the evening before you get a reminder with an idea. |
| ⭐ **Stars and your own photos** | Rate it and take a picture each time you cook it. With favourites, how often you cooked it and your notes, all seen only by you. |
| 📶 **Without internet** | Recipes and grocery lists open with no signal, and ticks are sent later. |
| 🏷️ **Categories by themselves** | Each recipe lands in its own kind: rice, kebabs, pizza, breads, sauces, cakes and more, all in the Folders tab. Move a recipe with a tap if it's in the wrong one. |
| 🥑 **Diets by themselves** | Sixteen of them, worked out from the ingredients: carnivore, keto, low carb, low calorie, high protein, paleo, Mediterranean, pescatarian, vegetarian, vegan, and free of gluten, dairy, egg, nuts, or pork and alcohol. Combine them with a category: keto sauces, vegan breads. |
| 🗂️ **Folders** | Sort recipes into folders and share a folder with family: everyone can see and add to it. |
| 🛒 **Grocery lists** | A recipe's ingredients are sorted into shop aisles and merged with what's already there. See what each dish still needs. Shared lists tick off together. What's **always at home**, like salt and oil, stays off. |
| 📅 **Plan my week** | Say what you feel like ("light on Monday, eating out Friday"), pick a diet or a time limit, and the week is filled from your own recipes, with dishes that share ingredients so you buy less. Swap what you don't like, then send the whole week to a grocery list. |
| 🌙 **The evening before** | "Tonight, for tomorrow: soak the beans." The plan shows what has to be soaked, marinated or thawed, and a reminder comes in the evening, at your time. |
| 🎬 **See a step in the video** | A **See it** button on the steps plays just that bit of the saved video, over and over, also while you cook. |
| 💸 **Make it cheaper** | The AI suggests cheaper ingredient swaps; switch each on or off and apply. |
| 🏠 **Home Screen widget** | Tonight's dinner and your grocery list, without opening the app. |
| 🖨️ **Print or PDF** | One recipe in the servings and units you cook it in, or a whole folder as a cookbook with a cover. |
| 🔗 **Share a recipe** | A link anyone can open; people with Dishstash can save it. |
| 👥 **People and limits** | Add family and friends. Per person: AI uses per day, storage, and whether they can use your AI. Anyone can use their own AI keys instead. |
| ☁️ **Cloud storage** | Keep videos and photos in Backblaze B2, Cloudflare R2, Google Drive, Dropbox or OneDrive instead of the server's disk, with a limit and a warning at 80%. Each person can also keep theirs in their own Google Drive, Dropbox or OneDrive. |
| 🚚 **Bring your recipes** | Coming from Paprika, Mealie or Tandoor? Import their export file: recipes, photos, times and notes, with categories as folders. |
| 🔄 **Updates itself** | The app follows your server: once the server has a new version, the phone tells you, downloads it, or installs it by itself while you're not using it. You choose under Settings → Updates. |
| 💾 **Backups** | The server backs itself up every night (to cloud storage too) and restores in one tap. Everyone can export their own recipes and import them anywhere. |
| 📊 **AI usage** | Everyone sees how much AI they used, on what, and what is left of their daily limit. The admin sees it for everybody, with the AI that answered and its tokens. |
| 📋 **Logs you can read** | Every recipe you save is one entry: saved, worth a check, or not saved and why, with each step a tap away. Search it, or copy just that entry to ask for help. Keys and passwords are always hidden. |
| 🔒 **Private by design** | Your server, your data. AI keys stay on the server, photos and videos open only with the server's grant, backups hold no secrets, and imports only reach the public internet. |

## 📸 Screens

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/show/save.png" width="100%" alt="Share a post, get a recipe: from Instagram, TikTok, YouTube or a website, with its video">

<br>

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/show/language.png" width="100%" alt="Any language, in yours: one tap turns a German recipe into English, with subtitles for the video too">

<br>

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/show/sorted.png" width="100%" alt="It sorts itself: by kind of dish and by diet, next to your own folders">

<br>

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/show/cook.png" width="100%" alt="Cook with your hands full: steps are read aloud, say next, back or timer">

<br>

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/show/shop.png" width="100%" alt="One list for everyone: sorted by aisle, shared with family, works without signal">

<br>

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/show/nutrition.png" width="100%" alt="Know what's on your plate: calories, protein, carbs and fat for the servings you cook">

<br>

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/show/server.png" width="100%" alt="Your server, your AI: Gemini, ChatGPT, Claude, or one that runs at home">

<br>

<img src="docs/in-the-browser.webp" width="100%" alt="Or in any browser: the same recipes on your computer, tablet or iPhone">

<br>

<img src="docs/on-an-iphone.webp" width="100%" alt="An app on iPhone too: add it to the home screen, it opens without internet and timers ring with it closed">

<br>

More screens, one by one, are in the [guide](https://github.com/ICHlMOKU/dishstash/wiki). The same guide is inside Dishstash, in the app and on the web page: Settings → **Guide**.

<sub>The phone pictures are drawn by every build, with sample recipes, so they always show the app as it is now.</sub>

## 📥 Install

### 📱 The app (Android)

1. On your phone, open the [Releases page](https://github.com/ICHlMOKU/dishstash/releases/latest), download `Dishstash-<version>.apk` and tap it. Android asks once to allow installing from your browser.
2. Open Dishstash, type your server's address and tap **Test**, then **Connect**.
3. On a new server, make the first account: it becomes the admin. The app asks for the server's **setup code** (below).
4. Switch on an AI: Settings → **Smart import**. A free Google Gemini key is the quickest way to start.

> [!NOTE]
> From 1.10.0 the app is signed with its own release key. Coming from an older version, uninstall it once and install the new one; your recipes are on the server and come straight back.

### 💻 In the browser

Open your server's address (`http://<your-server>:8484`, or the **WebUI** button on Unraid) and sign in with the same username and password. Everything the Android app does is there too, settings and logs included. On an iPhone, open the https address in Safari and tap Share → **Add to Home Screen**: it opens like an app ([more](https://github.com/ICHlMOKU/dishstash/wiki/Use-it-in-a-browser)).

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
| Port `8484` | The app connects here, and the web page opens here. |
| `/data` | Recipes, photos, settings and backups. **Back this folder up.** |
| `/videos` | Saved videos. They add up over time, so pick a disk with room. Without it, videos go inside `/data`. |
| `PUID`, `PGID` | Who owns the files. Defaults `99`/`100` (Unraid's `nobody:users`); on most Linux machines `1000`/`1000`. |
| `TZ` | Your time zone, for the meal plan's days and the nightly backup. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional: Ollama for smart import, such as `http://192.168.1.20:11434` and `gemma3:4b`. All the AIs can be set up in the app instead (Settings → Smart import). |
| `UPDATE_YTDLP` | Updates the video downloader on every start so Instagram, TikTok, YouTube and Facebook keep working. Default `true`. |
| `DISHSTASH_SETUP_CODE` | Optional: your own setup code for the first account. Empty: the server makes one. |
| `TRUSTED_PROXIES` | Optional: which proxies may say who is really connecting, for sign-in limits. Default: this machine and the local network, which covers Cloudflare's tunnel and Nginx Proxy Manager. |
| `TRANSCRIBE_VIDEOS` | `false` stops the server from writing down what's said in videos. Default `true`. |
| `LISTEN_WITH` | `ai` lets Google Gemini listen to videos instead of the server, until it's picked in Smart import. Default `server`. |
| `WHISPER_MODEL` | How well the server listens: `tiny`, `base`, `small` or `medium`. Bigger is better and slower. Default `small`. |
| `DISHSTASH_AUTO_BACKUP` | `false` turns the nightly backup off. Default on. |
| `DISHSTASH_UPDATE_CHECK` | `false` stops the server from asking GitHub whether there is a newer Dishstash (at most every six hours, or when the admin taps Check for updates). Default on. |

Check it's running: `http://<your-server>:8484/api/health` answers with `"app":"dishstash"` and its version. Never expose Ollama to the internet; only the Dishstash server talks to it.

## 🏗️ How it works

<p align="center">
<img src="docs/how-it-works.png" width="560" alt="The app on your phone talks to your Dishstash server. The server fetches recipes from Instagram, TikTok, YouTube, Facebook, Pinterest and websites, asks the AI you switched on (Ollama, Gemini, ChatGPT or Claude), and keeps videos and photos on its own disk or in Backblaze B2, Cloudflare R2, other S3 storage, Google Drive, Dropbox or OneDrive.">
</p>

1. **You share a post.** The app sends the link to your server, which fetches the post, its photo and its video (with yt-dlp for social sites) and writes down what's said in the video.
2. **Your AI reads it** into a recipe: title, times, ingredients, steps. Without an AI, simpler rules read recipe websites and tidy captions.
3. **Your server keeps it.** Recipes, folders, lists and settings are in one SQLite database in `/data`. Videos and photos are on the server's disk or in the cloud storage you connected, and then the app plays them from there. Links to photos and videos stop working by themselves: the server's own after a week or two, the cloud's after a few hours.
4. **Your phone keeps a copy** of the recipes, the lists and the week's plan, so they open without a connection.

AI keys and sign-ins stay on the server; the app shows only the last four characters of a key. Hands-free listening is done by the phone's own speech recognition, never by the server.

**In this repository:** `server/` is the server (Python, FastAPI, SQLite) with its tests in `server/tests` and the web page in `server/app/web`; `app/` is the Flutter app for Android; `Dockerfile` and `docker/` build the server's container; `docker-compose.yml` and `unraid/dishstash.xml` run it; `CHANGELOG.md` says what changed in each version, and the app shows it under About → What's new; `docs/` holds three of the pictures above; `LICENSE.md` says what you may do with all of it; `wiki/` is the guide, published to the [wiki](https://github.com/ICHlMOKU/dishstash/wiki) on every change; `.github/workflows/` builds the server image and the Android app on every change.

## 🧑‍🍳 Made by

<a href="https://github.com/ICHlMOKU"><img src="https://github.com/ICHlMOKU.png?size=120" width="72" alt="Armin (ICHlMOKU)"></a>

**Armin ([ICHlMOKU](https://github.com/ICHlMOKU))**: design, app and server. Found a problem or have an idea? [Open an issue](https://github.com/ICHlMOKU/dishstash/issues/new); Settings → Logs → tap the recipe → **Copy this one** gives what's needed to look into it.

**Credits:** nutrition data from USDA FoodData Central (public domain); ingredient pictures from Microsoft's Fluent Emoji (MIT licence); fonts Plus Jakarta Sans, Bricolage Grotesque and Vazirmatn (SIL Open Font License); icons on the web page from Lucide (ISC licence). The dishes in the pictures are real photos, free to use (CC0): [where each comes from](app/test/pictures/CREDITS.md).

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

<!-- gone through for 1.50.0 -->
