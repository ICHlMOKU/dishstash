The first account on a server is the **admin**. Only the admin sees Settings → **People on this server** and Settings → **Storage**, and sets up the server's AIs in Settings → Smart import.

- **Add a person:** **Add person**, then their name, a username and a password (at least 6 characters). Send them those and your server's address; they install the app, connect and sign in. At that first sign-in the app asks them to choose their own password, and the server allows nothing else until they have.
- **Each person's recipes are their own.** The admin sees how many recipes each person has, not the recipes themselves (their titles do appear in the server's [log](Logs-and-troubleshooting)). Share a folder or a grocery list to cook together.
- **⋮ next to a person:** **Set limits**, **Set a new password** (they're signed out on their phones, sign in with the new one and then choose their own) or **Delete account**. You can't delete your own account.
- **Invite links:** sharing a folder or a list makes an invite link. Only the owner of the folder or list can make one. Someone without an account can open it, make their own account on your server, and join straight away. No one can make an account without an invite or the admin. Taking someone out of a folder or a list also ends its invite links, so an old one can't bring them back.

## The AI

By default everyone on the server uses the AI the admin set up in Smart import, with the admin's keys. Only the admin can see or change those AIs, their keys and their order. The admin can turn it off for any one person (**Can use my AI**, below), and anyone can use **their own keys** instead ([how](Smart-import#your-own-keys)).

## Limits

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/13_people.png" width="40%" alt="People">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/13b_people_limits.png" width="40%" alt="Setting limits">
</p>

Tap a person (or ⋮ → **Set limits**). Leave a box empty for no limit. Nobody has a limit until you set one, and the admin is never limited.

- **Can use my AI** (on unless you turn it off). Off: their recipes are still saved but read without AI, and the import says why; nutrition, Translate and Make it cheaper say so too, and hands-free uses the phone's own voice. If they add their own keys, they use those instead. People shows "Your AI off".

- **AI uses per day** (only for the admin's AI: someone on their own keys isn't limited, and People shows "(own keys)"). One use is one recipe read by the AI (listening to its video included), one nutrition estimate (also the one that weighs ingredients for grams or ounces, once per recipe), one translation, subtitles for one video in one language, sorting up to 20 unclear recipes into [categories and diets](Save-recipes#categories) (once), one recipe read aloud in hands-free (however many steps, once a day), or one **Make it cheaper**. When the AI fails, the use is given back. When the day's uses are gone, their recipes are still saved but read without AI, and the import says so; nutrition, Translate and Make it cheaper say the limit is used up, and hands-free uses the phone's own voice. The count starts again at midnight, server time.
- **Storage in GB** (for example `1` or `0.5`). It counts their recipe videos and photos on the server and in the server's cloud storage, not what is kept in anyone's own Google Drive, Dropbox or OneDrive ([My storage](Storage#google-drive-dropbox-and-onedrive)). When it's full, new recipes are still saved, without their video, and the import says so.
- **No limits** in the same sheet takes both limits off and turns **Can use my AI** back on.

Under each person, People shows what they've used, for example **12 of 50 AI today · 320 MB of 1 GB**. ⋮ → **AI usage** shows a person's days and what the AI was used for ([AI usage](Smart-import#ai-usage)).
