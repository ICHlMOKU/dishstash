How to set up Dishstash and use every part of it. Dishstash is two pieces: a small **server** that runs in Docker on a machine you keep on, and the **Android app** that talks to it. On any other device, [use it in a browser](Use-it-in-a-browser). Your recipes, photos and videos live on your server (or the photos and videos in your own cloud storage).

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/main/docs/how-it-works.png" width="420" alt="The app talks to your server; the server fetches recipes, asks your AI, and keeps videos and photos on its disk or in cloud storage">

> **To get the most out of Dishstash, switch on an AI.** Google Gemini has a free tier, and the small, cheap models of ChatGPT and Claude work really well for a fraction of a cent per recipe ([which one to pick](Smart-import#which-one-to-pick)). Without one, it reads recipe websites and well-laid-out captions. With one, it also reads messy captions, recipes that are only spoken in the video, pasted text and scanned pages in any language, works out nutrition, translates and finds cheaper swaps; ChatGPT and Gemini also read the steps aloud. Use free local [Ollama](https://ollama.com) on your own machine, or your own Google Gemini, ChatGPT or Claude key; set it up in the app under Settings → Smart import ([how](Smart-import)).

1. [Install the server](Install-the-server): Docker Compose, `docker run` or Unraid, and how to reach it away from home.
2. [Install the app and connect](Install-the-app): the APK, testing your server's address, the first account, adding a friend, updates.
3. [Use it in a browser](Use-it-in-a-browser): on a computer, a tablet or an iPhone, with nothing to install.
4. [Save recipes](Save-recipes): sharing from Instagram, TikTok, Facebook, YouTube and websites; pasting, scanning and writing; categories and diets; videos; signing in to Instagram, TikTok and Facebook; languages.
5. [Smart import and the AIs](Smart-import): which one to pick, free or cheap; Ollama, Gemini, Claude and ChatGPT; keys and the Test button; the order; listening to videos; nutrition; making a recipe cheaper.
6. [Cook](Cook): the recipe page, servings, units (metric or US), ingredient pictures, cooking mode, timers, hands-free, subtitles for videos, the steps on your watch, favourites, stars and photos, translating, what can I cook, using food before it goes off, and using it without internet.
7. [Groceries, meal plan and folders](Groceries-meal-plan-and-folders): lists, what's always at home, the week's plan and its nutrition, the evening before, folders and printing them, the Home Screen widget, sharing with family.
8. [People](People): adding accounts, passwords, invite links, limits, everyone's own AI keys.
9. [Storage](Storage): keeping videos and photos in Backblaze B2, Cloudflare R2, Google Drive, Dropbox or OneDrive, for the server or in each person's own account.
10. [Backups](Backups): exporting and importing your recipes, bringing them from Paprika, Mealie or Tandoor, the server's nightly backups, restoring, a dead disk.
11. [Logs and troubleshooting](Logs-and-troubleshooting): what the server and the phone did, where to look when something goes wrong, and what the messages mean.

**This guide is in Dishstash too:** Settings → **Guide**, in the app and on the web page. It has a search, it always fits the version you have installed, and it opens without internet (its pictures need a connection). The question mark at the top of screens such as Smart import, Storage and Backups opens it at the right page.

Dishstash is free for anything that isn't commercial; selling it isn't allowed ([licence](https://github.com/ICHlMOKU/dishstash/blob/main/LICENSE.md)).

What changed in each version: [CHANGELOG](https://github.com/ICHlMOKU/dishstash/blob/main/CHANGELOG.md).

This guide is for Dishstash 1.47.0.
