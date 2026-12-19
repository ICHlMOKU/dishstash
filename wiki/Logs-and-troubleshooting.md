## Logs

Settings → **Logs**:

- **Server** (admin only): one line for everything anyone changes, with their name ("Alex deleted recipe 12", "Sam added a person"); every import, who it was for, how the post was read, whether the AI read it and whether its video was kept, and why one failed; which AI answered, whose key it was and how fast; sign-ins and failed sign-ins; limits used up and AI turned off for someone; videos and photos moved to or deleted from cloud storage, and the cloud filling up; and every request that failed, with the reason.
- **This phone**: one line for everything you change from this phone ("Edited recipe 7", "Units: Metric", "Connected cloud storage"), every request to the server that failed and why, every change of network (Wi-Fi or mobile data, signal, adblocker, DNS), and crashes. The same problem repeating (a screen retrying while the server can't be reached) is one line with a count.

Reading isn't logged, and what you type is never logged.

**Problems** shows only warnings and errors. **Copy** or **Share** sends the log, for example to whoever helps you. Keys, passwords and sign-in cookies are always replaced with `[hidden]`.

The server also writes its log to `/data/logs/dishstash.log`, and Docker shows it (`docker logs dishstash`, or the log icon on Unraid).

## Common problems

| What you see | What to do |
| --- | --- |
| The app can't reach the server | Settings → Use a different server → type the address → **Test**. The red message says what's wrong ([Install the app](Install-the-app#connect-to-your-server)). |
| An Instagram post saves without its video | Sign in to Instagram in Settings → Smart import. |
| A recipe came out with missing ingredients | Switch on an AI ([Smart import](Smart-import)), or edit the recipe. If the caption was plain and still read wrong, send the server log and the post's link. |
| Smart import says no AI answered | Settings → Smart import → **Test** on each card. A red card says why (wrong key, out of quota, Ollama not reachable). |
| Instagram, TikTok or Facebook stop working | Keep `UPDATE_YTDLP` on and restart the container: the downloader updates on every start. |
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
| "… refused the key" under Storage | The key ID or secret key is wrong, or the key can't read and write that bucket ([Storage](Storage#connect)). |
