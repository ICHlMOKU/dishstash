The whole of Dishstash also works in a browser, on an iPhone, a tablet or a computer. There's nothing to download: the page comes from your own server and updates with it.

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/main/docs/in-the-browser.webp" width="720" alt="Dishstash on a computer and on a phone, in the browser">

## Open it

1. Open your server's address: its https address ([how to get one](Install-the-server#using-the-app-away-from-home)), or `http://<your-server>:8484` at home. On Unraid, click the Dishstash icon and then **WebUI**.
2. Sign in with the same username and password as in the app.

It's the same account, so what you save, tick or plan in one place is there in the other.

> **Use the https address if you can.** Browsers only allow use without internet, hands-free and timers with the page closed on https. At a plain home address everything else works.

On a new server the page asks for the **setup code** and makes the first account, the admin ([where the code is](Install-the-server)).

## Put it on the home screen

<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/main/docs/on-an-iphone.webp" width="720" alt="Dishstash on an iPhone, opened from the home screen">

- **iPhone and iPad:** open the page in Safari, tap **Share**, then **Add to Home Screen**. Open it from the new icon and sign in once more.
- **Android and computers:** in Chrome or Edge, open the menu (the three dots) and choose **Install app** or **Add to home screen**.

It then has its own icon and opens in its own window. Settings → **This device** shows what works on that device, and switches on the rest.

## Save from Instagram on an iPhone

Copy the post's link, open Dishstash, tap **+** and **Paste the link you copied**.

To have Dishstash in the Share list itself, set this up once in the iPhone's Shortcuts app:

1. Tap **+** for a new shortcut and name it Dishstash.
2. Open its details (the **i**) and turn on **Show in Share Sheet**.
3. Add the action **URL Encode**. It takes the Shortcut Input.
4. Add the action **Open URLs**. Paste `https://<your-server>/save?url=` in it, with **URL Encoded Text** right behind.

It opens in Safari, so sign in there once too. Settings → This device has the same steps with your own address filled in.

## What you can do

- **Save a recipe:** the button at the top left, or just paste a link anywhere on the page. Text and photos of a cookbook page work too; on a computer you can drop them in.
- **Read and cook:** ingredients stay beside the steps. Change the servings or units, tick ingredients to put only those on the grocery list, and start a timer from any step that says how long. **Start cooking** shows one big step at a time: use the arrow keys or the space bar.
- **Hands-free:** while cooking, tap the microphone and say next, back, repeat, ingredients, "timer ten minutes", "ask" with a question, or stop. On an iPhone, wait until the step has been read; if the home screen app can't listen, open Dishstash in Safari. The browser turns speech into words and may send the sound to its maker for that.
- **Timers:** allow notifications and they also ring with the page closed.
- **The evening before:** Settings → **This device** → Remind me, for a message when tomorrow's meal has to be soaked, marinated or thawed, or some food goes off ([more](Groceries-meal-plan-and-folders#the-evening-before)).
- **Without internet:** recipes, folders, the plan and lists open with no signal, and ticks are sent later. Signing out removes the copy from that device.
- **Folders, groceries and people:** as in the app, with sharing by link.
- **Meal plan:** the whole week beside each other on a computer. Drag a meal to another day, or let [Plan my week](Groceries-meal-plan-and-folders#plan-my-week) fill it.
- **Settings:** all of them. [Smart import](Smart-import), [People](People), [Storage](Storage), [Backups](Backups) and [Logs](Logs-and-troubleshooting) are where they are in the app.

## What the Android app does better

- Signing in to Instagram, TikTok or Facebook for private posts: in the app you just sign in. A web page isn't allowed to see that sign-in, so from a computer it takes a cookies file. A sign-in made in the app counts on the web page too, and the admin can let others use theirs.
- The Share button in other apps works right away.
- Hands-free can be interrupted while it reads, on every phone.
