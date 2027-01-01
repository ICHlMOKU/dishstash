## Logs

Settings → **Logs**, newest first. The first line of each entry says what happened; the small lines under it are the details. It's still there after an update or a restart.

**Saving a recipe is one entry**, and so is translating one, making subtitles, working out nutrition and finding the steps in a video. Each says how it went:

| It says | It means |
| --- | --- |
| **Saved**, **Done** | All fine. |
| **Check it** | It worked, but something is missing, or no AI read the recipe. The line under it says what. |
| **Already saved** | You had that recipe. |
| **Cancelled** | Someone tapped Cancel while it was being saved. Nothing was kept. |
| **Not saved**, **Failed** | Nothing came of it, and why. |

Tap it for every step on the way, with the seconds since it began. **Copy this one** copies that entry with its steps, which is the best thing to send when you ask for help.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/12_logs.png" width="40%" alt="The server log">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/12_logs_steps.png" width="40%" alt="One recipe opened, with every step">
</p>

**Above the log** is what it's from; tap it for all of it. Server: its version and how long it has been running, how many recipes, videos and people it has, the AIs that are on, where videos are kept, the versions of the helper programs, and free disk space. This phone: the app's version, the phone and its Android version, the server's address and version, your account, and the network. These lines go along when you copy or share the log.

**Server** (admin only):

- **Everything anyone changes**, with who, which recipe, folder or list by name, and what exactly: "servings: 4 → 6", the ingredients that were added or removed, the meal that moved from one day to another. Other people's notes, stars and targets for a day aren't in it, only that they changed them.
- **Every recipe saved, step by step**: the link, the words under the post, what kind of video it is (size, sharpness, pictures a second, length), what was said and shown in it, which web pages of the creator were looked at and why one was or wasn't taken, which AI read it, and what came out (ingredients, which of them have no amount, steps, servings, language), or why it failed. The last line says where the time went: downloading, listening, looking at the screen, the AI.
- **Every video somebody watches**: how much of it, how fast it started, how often it stopped to wait and for how long, whether it ran slow, and what kind of video it is. A browser also says how many pictures it had to skip.
- **Every AI answer**: which AI and model, whose key, what it was asked for (reading a recipe, translating, weighing ingredients…), how long it took, how many tokens it used, and what it answered, in short. When one fails, why, and which is asked next.
- **Nutrition**: the numbers, and what every ingredient was counted as, with its weight and calories, or that it wasn't found in the food table.
- **The Home Screen widget**: what it shows, each time that changes.
- **Steps read aloud**: the step's first words, for whom, and whether it was new or the kept copy.
- **Requests that failed**, with who asked and the server's reason, and answers that took longer than 4 seconds.
- Sign-ins and failed sign-ins, limits used up, cloud storage moves and warnings, backups.

**This browser** (on the web page): what you changed, from what to what, and how long it took, the connection going and coming back, timers, what hands-free heard, and errors. Search, copy or save it. It keeps the last 600 lines, in that browser only.

**This phone**:

- What you do: recipes and folders you open, tabs, changes and what exactly changed, imports and how they ended, with how fast the server answered.
- **Cooking**: which step, each step read aloud and in which voice, every command hands-free heard and what it took it for, short things it heard and didn't understand, and each timer (when it was set, for how long, when it was up, when you stopped it).
- Requests that failed and why, every change of network (Wi-Fi or mobile data, signal, adblocker, DNS), and crashes. The same problem repeating is one line with a count.

Passwords and searches are never logged, and your own notes, stars and targets only in your own phone's or browser's log (and in the server's when you're the admin). The server's log does name recipes, folders, groceries, planned meals, food at home and imported links with what is in them, also other people's: the admin can read those there.

**Search** finds any word in the log. **Problems** shows only what went wrong, **Saved recipes** only the recipes people saved. **Copy** or **Share** sends the log, for example to whoever helps you. Keys, passwords and sign-in cookies are always replaced with `[hidden]`; names, links and your server's address are not, so look it over before posting it in public.

The phone keeps its last 1,000 lines. The server writes its log to `/data/logs/dishstash.log` too, and Docker shows it (`docker logs dishstash`, or the log icon on Unraid).

## Common problems

| What you see | What to do |
| --- | --- |
| The app can't reach the server | Settings → Use a different server → type the address → **Test**. The red message says what's wrong ([Install the app](Install-the-app#connect-to-your-server)). |
| An Instagram post saves without its video | Sign in to Instagram in Settings → Smart import. |
| A recipe came out with missing ingredients | Switch on an AI ([Smart import](Smart-import)), or edit the recipe. If the caption was plain and still read wrong, open that recipe in Settings → Logs, tap **Copy this one** and [send it](https://github.com/ICHlMOKU/dishstash/issues/new). |
| "The AI didn't answer, so nothing was saved" | The AI was asked twice, or every AI you have on was asked, and none answered. Save the link again in a moment. If it keeps happening, **Test** your AI in Settings → Smart import. |
| "The AI didn't answer, so this was read without it" | The recipe was saved from the description by simple rules. Check the ingredients and steps, or delete it and save the link again. |
| "The AI settings were changed meanwhile" | Someone switched between the server's AI and their own while this waited its turn. Ask for it again. |
| "Your server doesn't answer. Tap Subtitles to try again" | The connection was gone for a while. Pick the language again; if the server finished meanwhile, they open at once. |
| "Android won't put it over this app, because this one was signed with another key" | The app you have was built by somebody else, or is from before 1.10.0. Uninstall it and install the new one: everything is on your server. |
| "Version … isn't on GitHub yet" | Your server runs a version of its own. Nothing to do; the app you have works. |
| A video is choppy, or looks like slow motion | Watch it for ten seconds, close it, and look in Settings → Logs for **watched the video**. "It stopped to wait" means the connection to your server is too slow for that video. "Pictures were skipped" means the device can't keep up. With neither, and in the phone app: [send that entry](https://github.com/ICHlMOKU/dishstash/issues/new) with your phone's name. |
| "Nobody speaks in this video, so there are no subtitles" | The server heard only music or sounds. What is written in the picture isn't translated. |
| "The AI left some lines out, so the subtitles weren't kept" | Pick the language again. If a small Ollama model keeps doing it, put another AI first in Smart import. |
| "The server was restarted before this was finished" | An update or restart cut it off. Save the link again. |
| Smart import says no AI answered | Settings → Smart import → **Test** on each card. A red card says why (wrong key, out of quota, Ollama not reachable). |
| Instagram, TikTok, YouTube or Facebook stop working | Keep `UPDATE_YTDLP` on and restart the container: the downloader updates on every start. |
| Hands-free doesn't react | Settings → Logs → This phone shows what it heard. Turn the volume down a little so its voice doesn't cover yours ([Hands-free](Cook#hands-free)). |
| "Restoring didn't work, so nothing was changed" | Everything is as it was. Settings → Logs says why; often the disk is full or the backup file is damaged. Try another backup. |
| "The server is still saving something, so nothing was restored" | Something big was being saved, such as an import of many recipes. Wait a minute and restore again. |
| "A backup is being restored on the server" | It takes a few seconds. Try again then; you may have to sign in again. |
| "This version of the app is too old to tick things off" | Update the app on that phone; ticking needs version 1.33 or newer. |
| "Update your Dishstash server to tick things off" | The app is newer than the server. Update the Dishstash container. |
| "Keep the app open until you're back online" on a grocery list | The phone couldn't save your ticks, most likely because it's full. They're sent when the connection is back, as long as the app stays open. Free some space. |
| "Keep this page open until you're back online" on a grocery list | The browser has no room left, or keeps nothing (a private window). Your ticks are sent when the connection is back, as long as the page stays open. |
| "A backup was restored while this was importing" | Save the link again. |
| "Check these on the list" on a grocery list | You ticked or unticked those before Dishstash was updated, and it isn't certain that it arrived. Look whether they're right, then tap **OK**. |
| "Restoring failed half way, and the server couldn't go back either" | Very rare: the disk is full or broken. Make room, restart Dishstash, then restore the backup the message names (the newest one marked **Taken before a restore**). |
| "The server couldn't keep the file among its backups" | The restore worked. Only keep the file you uploaded yourself, as there was no room for it on the server. |
| Hands-free reads with a robot voice | No AI with a voice answered: switch on ChatGPT or Google Gemini in Smart import. The server's log says why one failed. |
| A timer doesn't ring | Allow notifications for Dishstash in the phone's settings. In a browser: Settings → This device; an iPhone needs Dishstash on the home screen. |
| Videos fill the disk | Map `/videos` to a disk or share with room. |
| "Read without AI: today's AI limit is used up" | The person's daily AI uses are gone ([People → Limits](People#limits)); it starts again at midnight. |
| "Read without AI: the admin turned off their AI for you" | Turn **Can use my AI** back on for them in People, or they add their own keys ([Smart import](Smart-import#your-own-keys)). |
| "Saved without its video: the storage limit is reached" | The person's storage limit is full. Raise it in People, or remove videos they don't need. |
| "Cloud storage is full" | New videos and photos stay on the server. Raise the limit or free space ([Storage](Storage#the-limit)). |
| "… is a private or home-network address" | The link points inside a home network; only public web pages are imported. |
| "You have 5 imports going already" | Wait for one to finish, then try again. |
| "That setup code isn't right" | Use the code from the server's log or `setup-code.txt` ([The setup code](Install-the-server#the-setup-code)). |
| "Choose your own password first" | The admin made or reset your password: the app asks for your own, and nothing else works until then. |
| "Use https:// for an address on the internet" | Plain http is only for home-network addresses. Use your https domain away from home. |
| "App not installed" when updating to 1.10.0 or later | The app has a new signing key: uninstall the old one first ([Install the app](Install-the-app#update-the-app)). |
| "… refused the key" under Storage | The key ID or secret key is wrong, or the key can't read and write that bucket ([Storage](Storage#backblaze-cloudflare-r2-or-other-s3-storage-admin)). |
