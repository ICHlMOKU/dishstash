# Changelog

All notable changes to Dishstash. The app (APK) and the server image are released together;
the version is the app's version.

## [1.3.0] - 2026-12-18

### Added
- Facebook sign-in in Settings → Smart import, like Instagram and TikTok, so the server can read
  Facebook videos and reels and save their videos.
- Facebook share links (`facebook.com/share/r/…`, `/share/v/…`) are followed to the post, signed in
  when a Facebook sign-in is saved.
- The server image also runs on 64-bit ARM (Raspberry Pi, ARM NAS boxes).
- `docker-compose.yml` for any Docker host; the readme covers Compose, `docker run` and Unraid.

### Changed
- Release notes come from this changelog.

## [1.2.1] - 2026-12-18

### Fixed
- Adding ingredients to a grocery list from a recipe. Picking ingredients now shows an
  "Add N to groceries" button in the bottom bar, and the picks clear once they are on the list.
  Before, picking only ticked the rows and the add was a small unlabelled basket.
- Persian units on the grocery list: گرم, کیلو, لیتر, پیمانه, فنجون, قاشق غذاخوری, قاشق چای‌خوری,
  حبه and عدد are read as amounts (`۳۵۰گرم چرخ کرده` → `چرخ کرده · 350 g`).
- Reading without Smart import: Persian part headings such as `برای کوبیده مرغ ✅👇`, `طرز تهیه`
  and `نکات` start their own ingredient group, the steps or the notes, so no part is lost.

### Changed
- The grocery button on a recipe is labelled "Add all" when nothing is picked.

## [1.2.0] - 2026-12-17

### Added
- Dark mode, following the phone's setting.
- Home: round quick filters (videos, quick recipes, each source), and a row of the newest saves.
- A play mark on recipes whose video is saved.
- Persian text lines up on the right.
- Each build is attached to a release on this page.

### Changed
- New look: Plus Jakarta Sans and Bricolage Grotesque, with Vazirmatn for Persian; pale sage page
  with white cards; floating menu bar with a + for saving a recipe from any tab.
- Recipe page: the photo or video across the top with a play button; Ingredients, Steps and Notes
  in one switch; amounts in their own column; Start cooking fixed at the bottom.

### Server
- The recipe list says which recipes have a saved video (`has_video`).

## [1.1.0] - 2026-12-17

First public release.

### Added
- Save recipes from Instagram, TikTok, YouTube, Pinterest and recipe websites, from shared text
  and from photos of a page.
- Instagram and TikTok sign-in inside the app, so the server can save their videos.
- Videos are saved on the server and play in the app; the storage path is chosen in the container.
- Smart import with Ollama: captions read part by part, spoken words in the video written down.
- Folders, meal plan, shared grocery lists with aisles, cooking mode, scaling, cheaper swaps.
