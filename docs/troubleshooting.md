# Logs and troubleshooting

## Logs

Settings → **Logs**:

- **Server** (admin only): what the server did: imports and how each post was read, which AI answered and how fast, grocery adds, sign-ins, and every request that failed.
- **This phone**: what the app did and every request to the server that failed. The same problem repeating (a screen retrying while the server can't be reached) is one line with a count.

**Problems** shows only warnings and errors. **Copy** or **Share** sends the log, for example to whoever helps you. Keys, passwords and sign-in cookies are always replaced with `[hidden]`.

The server also writes its log to `/data/logs/dishstash.log`, and Docker shows it (`docker logs dishstash`, or the log icon on Unraid).

## Common problems

| What you see | What to do |
| --- | --- |
| The app can't reach the server | Settings → Use a different server → type the address → **Test**. The red message says what's wrong ([Install the app](app.md#connect-to-your-server)). |
| An Instagram post saves without its video | Sign in to Instagram in Settings → Smart import. |
| A recipe came out with missing ingredients | Switch on an AI ([Smart import](smart-import.md)), or edit the recipe. If the caption was plain and still read wrong, send the server log and the post's link. |
| Smart import says no AI answered | Settings → Smart import → **Test** on each card. A red card says why (wrong key, out of quota, Ollama not reachable). |
| Instagram, TikTok or Facebook stop working | Keep `UPDATE_YTDLP` on and restart the container: the downloader updates on every start. |
| Videos fill the disk | Map `/videos` to a disk or share with room. |
