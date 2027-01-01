## Install

On your Android phone, open the [Releases page](https://github.com/ICHlMOKU/dishstash/releases/latest), download `Dishstash-<version>.apk` and tap it. Android asks once to allow installing from your browser; allow it.

## Connect to your server

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/00_connect_test.png" width="40%" alt="Testing the server address">
</p>

1. Open Dishstash and type your server's address: a domain such as `recipes.yourdomain.com`, or a home address such as `192.168.1.20:8484`. A domain gets `https://` in front by itself, a home address gets `http://`.
2. Tap **Test**. Green means Dishstash answered, and shows its version. Red says what's wrong:
   - *Can't find …*: the name doesn't exist yet or is misspelled, or the phone is offline.
   - *… was found, but nothing answered on port …*: wrong port, or the container isn't running.
   - *… secure (https) connection failed*: for an address on your home network, type `http://` in front.
   - *Something answered …, but it isn't Dishstash*: the port or the domain points at another app.
   - *… works, but the server behind it didn't answer (error 502/530…)*: your tunnel or proxy is up but can't reach the container.
3. Tap **Connect**. On a new server, make the first account: it becomes the **admin**. On a server that already has people, sign in.
4. Signing in with a password the admin made for you (a new account, or a reset)? The app asks you to choose your own first.

**Giving the app to a friend:** add them in Settings → People with a username and a password, then send them the app, your server's address and those two. They connect, sign in, and choose their own password. Or share a folder or a grocery list with them: the invite link lets them make their own account.

To switch servers later: Settings → **Use a different server**.

**Next, switch on an AI.** You need one to get the most out of Dishstash, and a Google Gemini key is free: Settings → **Smart import** ([which one to pick](Smart-import#which-one-to-pick)). Without one, it reads recipe websites and well-laid-out captions only.

**Plain http or https:** the app uses https unless the address is on your home network (such as `192.168.…`, `10.…` or a name without dots). It never uses plain http for an address on the internet, and under the Test result it warns when the connection isn't encrypted.

**Your sign-in on the phone** is kept encrypted by Android's own key store, and stays signed in while you use the app (up to 6 months, then sign in again; 2 months unused signs you out). Settings → **Signed-in phones** lists every phone signed in to your account, and signs out any of them.

## Update the app

Update the [server](Install-the-server#updating) first. The app asks your server which version it has, and offers exactly that one, never a newer one:

1. On the Recipes tab a card says **Dishstash … is ready**. Tap **Update**. (It's under Settings → **Updates** too.)
2. The first time, Android wants you to allow Dishstash to install apps: tap **Open that page**, switch it on, and come back.
3. It downloads, Android may ask once more, and Dishstash closes for a moment. Open it again, or tap the notification.

**Settings → Updates** shows which version this phone and your server have. **Check for updates** looks right away. Below it you choose what happens when your server has a new version:

- **Tell me:** a notification; you tap **Update**.
- **Download on Wi-Fi, then ask:** it's on the phone already when you're told, so installing takes a moment.
- **Install automatically:** it downloads on Wi-Fi and installs when you're not using the app, never while a timer runs or a recipe is half written. That needs Android 12 or newer; if your phone wants a tap after all, you're told instead.

The phone looks a few times a day, also when Dishstash is closed; **Check automatically** turns that off. Each message comes once per version and makes no sound. For the admin, the phone also says when there is a newer Dishstash than the server has.

The update comes from Dishstash's page on GitHub, and Android only takes it when it's signed with the same key as the app you have. You can also download the APK there and install it yourself. The first version that can do this is 1.41.0, so that one has to be installed by hand once.

Your recipes are on the server, so nothing is lost. Settings → **About Dishstash** shows the app's and the server's versions, and **What's new** lists every version and what changed in it. After an update it also shows by itself, once, in the app (Settings → Updates can turn that off) and on the web page.

**Once, when you first install 1.10.0 or later:** the app is signed with its own release key instead of the old one, so Android won't install it over an older version ("App not installed"). Uninstall the old Dishstash, install the new one, connect and sign in: everything comes back from the server. After that, updates install over each other again.

**For whoever builds the app (the GitHub repository's owner):** the release key is made by GitHub Actions the first time the repository has a secret called `SIGNING_PASSPHRASE` (Settings → Secrets and variables → Actions → New repository secret): a long random passphrase of at least 20 characters, also kept in your password manager. The key is kept in the repository only encrypted with it, and every build checks the APK was signed with it before publishing. Without the secret, builds are signed with a throwaway key, say so in the build, and are never published.

**Deleted the app, or a new phone?** Install it, connect to the same server and sign in: your recipes, folders, lists and settings (such as units) are all on the server and come straight back. To keep a copy of your own as well, see [Backups](Backups).
