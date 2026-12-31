Your recipes live on your server, so deleting the app or changing phones loses nothing: install it, connect to the same server and sign in, and everything comes back (settings such as units too). Backups are for the other risks: a mistake, or the server's disk dying.

## Export my recipes (everyone)

Settings → **Export my recipes**: one file (`dishstash-recipes-<date>.zip`) with all your recipes, their photos, your favourites, notes and cooked counts, your folders, your grocery lists and your settings. Switch on **Include videos** for the saved videos too (a much bigger file). The phone's browser downloads it; keep it somewhere safe, such as Google Drive.

Settings → **Import recipes** loads such a file back, on this server or another one: the browser opens a page, you pick the file, and it says what was added. Recipes you already have (the same link, or the same title and ingredients) are skipped, so importing twice doesn't double anything. Folders and grocery lists with the same name are merged.

### From Paprika, Mealie or Tandoor

The same **Import recipes** reads what these apps export. You get the recipes with their photos, times, servings, notes and links; recipes you already have are skipped, and one that can't be read is left out and counted.

| From | How to get the file | Good to know |
| --- | --- | --- |
| **Paprika** | Settings → **Export Recipes** → **Paprika Recipe Format** (on a computer: File → Export). You get a `.paprikarecipes` file. | Categories become folders, favourites stay favourites. |
| **Mealie** | As an admin: Settings → **Admin settings** → **Backups**. Make one and download it. | Categories become folders. A backup holds the recipes of everyone on that Mealie server. |
| **Tandoor** | **Export**, with **Default** as the format. | Ingredients keep the step they belong to as a heading. |

Pick the file as it is; don't unpack it. Recipes from **Nextcloud Cookbook** (its folder as a zip) work as well.

The upload link works once, within 15 minutes, and the download link for an hour; tap the button again for a new one. An import goes in whole or not at all: if something stops it halfway, nothing is added and you can simply try again. A recipe or a photo in the file that can't be read is left out, and the rest comes in. A zip with a password can't be read: export again without one. An import file can be up to 8 GB, the server needs room for it, and videos in it count toward your storage limit; a "video" in it that isn't really one is left out.

## Server backups (admin)

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/16_backups.png" width="40%" alt="Backups">
</p>

Settings → **Backups**.

- **Every night** after 3 am (server time) the server copies its database: every account, recipe, folder, list, plan and setting. The last 7 are kept. So are the last 5 you made yourself, and the state before each of the last 3 restores; every one is a file of its own. Which ones are the last goes by the order they were made in, also when the server's clock was changed in between.
- **No secrets in backups:** no one's sign-in, no AI keys, no cloud storage secret or Google Drive, Dropbox and OneDrive sign-ins (nor the sign-in apps' secrets), and no Instagram, TikTok or Facebook sign-ins. Someone who gets hold of a backup file can't sign in as anyone or use your keys. Passwords are only there as scrambled versions that can't be turned back.
- **With cloud storage connected for the server** ([Storage](Storage)), each copy goes there too (in `backups/`, counted toward your limit), so a dead disk loses nothing.
- **Back up now** makes a copy straight away.
- Tap a backup to **Restore** it (the server goes back to how it was then; what changed since is lost, and the state before is backed up first, so you can undo it) or to **Download** it to the phone. After a restore **everyone signs in again**, and the server keeps the AI keys, storage secret and storage sign-ins it has now.
- **People's own keys and sign-ins** (their own AI keys, their Google Drive, Dropbox or OneDrive, Instagram, TikTok and Facebook) stay with them after a restore. Who is only in the backup, or was removed since, connects theirs again; the message after the restore says who. With a backup from before 1.33 that is also anyone who changed their password since it was made. The Instagram, TikTok and Facebook sign-ins of someone who isn't in the backup are kept for two weeks from the restore that left them out, so undoing it brings them back.
- **While it restores**, which takes a few seconds, whatever anyone saves waits or is told to try again. That goes for a second restore too. What was saved before that is in the copy made for undoing.
- **If a restore fails, nothing changes:** the server goes back to how it was, sign-ins and keys included, and says so. No older backup is removed for it either. Settings → Logs says why.
- **Restore from a file**: pick a backup you downloaded (`dishstash-….db`). Everything on the server is replaced by it.

Photos and videos are files, not part of these backups: keep them in cloud storage, or keep the server's data folder (and `/videos`) on a disk that is backed up. Backups are also in the server's data folder, under `backups/`.

## If the server's disk dies

1. Install the server again ([Install the server](Install-the-server)) and make an account.
2. Connect the same cloud storage in Settings → Storage (for Google Drive, Dropbox or OneDrive: set up the sign-in apps again first).
3. Settings → Backups lists the copies in the bucket. Restore the newest one; sign in again with your old account.
4. Add the AI keys again in Smart import (backups never hold them), and sign in to Instagram, TikTok and Facebook again. Everyone who kept videos and photos in their own Google Drive, Dropbox or OneDrive connects it again in My storage.

Without cloud storage, restore from a backup you downloaded (**Restore from a file**), and import people's exports if they made any.
