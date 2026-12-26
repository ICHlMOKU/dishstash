How to set up Dishstash and use every part of it. Dishstash is two pieces: a small **server** that runs in Docker on a machine you keep on, and the **Android app** that talks to it. Your recipes, photos and videos live on your server (or the photos and videos in your own cloud storage).

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/main/docs/how-it-works.png" width="420" alt="The app talks to your server; the server fetches recipes, asks your AI, and keeps videos and photos on its disk or in cloud storage">

> **To get the most out of Dishstash, switch on an AI.** Google Gemini has a free tier, and the small, cheap models of ChatGPT and Claude work really well for a fraction of a cent per recipe ([which one to pick](Smart-import#which-one-to-pick)). Without one, it reads recipe websites and well-laid-out captions. With one, it also reads messy captions, recipes that are only spoken in the video, pasted text and scanned pages in any language, works out nutrition, translates and finds cheaper swaps; ChatGPT and Gemini also read the steps aloud. Use free local [Ollama](https://ollama.com) on your own machine, or your own Google Gemini, ChatGPT or Claude key; set it up in the app under Settings → Smart import ([how](Smart-import)).

1. [Install the server](Install-the-server): Docker Compose, `docker run` or Unraid, and how to reach it away from home.
2. [Install the app and connect](Install-the-app): the APK, testing your server's address, the first account, adding a friend, updates.
3. [Save recipes](Save-recipes): sharing from Instagram, TikTok, Facebook, YouTube and websites; pasting, scanning and writing; categories and diets; videos; signing in to Instagram, TikTok and Facebook; languages.
4. [Smart import and the AIs](Smart-import): which one to pick, free or cheap; Ollama, Gemini, Claude and ChatGPT; keys and the Test button; the order; listening to videos; nutrition; making a recipe cheaper.
5. [Cook](Cook): the recipe page, servings, units (metric or US), ingredient pictures, cooking mode, timers, hands-free, favourites and notes, translating, what can I cook, and using it without internet.
6. [Groceries, meal plan and folders](Groceries-meal-plan-and-folders): lists, picking ingredients, the week's plan, folders, sharing with family.
7. [People](People): adding accounts, passwords, invite links, limits, everyone's own AI keys.
8. [Storage](Storage): keeping videos and photos in Backblaze B2, Cloudflare R2, Google Drive, Dropbox or OneDrive, for the server or in each person's own account.
9. [Backups](Backups): exporting and importing your recipes, the server's nightly backups, restoring, a dead disk.
10. [Logs and troubleshooting](Logs-and-troubleshooting): what the server and the phone did, where to look when something goes wrong, and what the messages mean.

Dishstash is free for anything that isn't commercial; selling it isn't allowed ([licence](https://github.com/ICHlMOKU/dishstash/blob/main/LICENSE.md)).

What changed in each version: [CHANGELOG](https://github.com/ICHlMOKU/dishstash/blob/main/CHANGELOG.md).
