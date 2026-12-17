# Dishstash guide

How to set up Dishstash and use every part of it. Dishstash is two pieces: a small **server** that runs in Docker on a machine you keep on, and the **Android app** that talks to it. Your recipes, photos and videos live on your server.

> **Dishstash works best with an AI switched on.** Without one, it reads recipe websites and well-laid-out captions. With one, it also reads messy captions, recipes that are only spoken in the video, pasted text and scanned pages in any language, works out nutrition and finds cheaper swaps. Use free local [Ollama](https://ollama.com) on your own machine, or your own Google Gemini, ChatGPT or Claude key; set it up in the app under Settings → Smart import ([how](smart-import.md)).

1. [Install the server](install-server.md): Docker Compose, `docker run` or Unraid, and how to reach it away from home.
2. [Install the app and connect](app.md): the APK, testing your server's address, the first account, updates.
3. [Save recipes](saving-recipes.md): sharing from Instagram, TikTok, Facebook, YouTube and websites; pasting, scanning and writing; videos; signing in to Instagram, TikTok and Facebook; languages.
4. [Smart import and the AIs](smart-import.md): Ollama, Gemini, Claude and ChatGPT; keys and the Test button; the order; listening to videos; nutrition; making a recipe cheaper.
5. [Cook](cooking.md): the recipe page, servings, units (metric or US), ingredient pictures, cooking mode.
6. [Groceries, meal plan and folders](groceries-plan-folders.md): lists, picking ingredients, the week's plan, folders, sharing with family.
7. [People](people.md): adding accounts, passwords, invite links.
8. [Logs and troubleshooting](troubleshooting.md): where to look when something goes wrong, and what the messages mean.

What changed in each version: [CHANGELOG](../CHANGELOG.md).
