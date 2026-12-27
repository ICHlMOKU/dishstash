Recipe videos and photos are kept on your server. They can be kept in **cloud storage** instead; the recipes themselves always stay on the server.

- **The server's storage** (admin): Settings → **Storage**. Backblaze B2, Cloudflare R2 or another S3 service, or a Google Drive, Dropbox or OneDrive account. It holds everyone's videos and photos, and the server's backups.
- **My storage** (everyone): Settings → **My storage**. A person's own Google Drive, Dropbox or OneDrive, for their own recipes' videos and photos. It comes first for their recipes, and what is in it doesn't count toward the storage limit the admin set for them.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/14b_storage_connected.png" width="40%" alt="The server's storage">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/14e_my_storage_connected.png" width="40%" alt="My storage">
</p>

## Which storage

| Storage | Free | After that |
| --- | --- | --- |
| **Backblaze B2** | the first 10 GB | about US$0.007 per GB a month |
| **Cloudflare R2** | 10 GB a month | about US$0.015 per GB a month |
| **Other S3** (Wasabi, MinIO, Amazon S3…) | depends | depends |
| **Google Drive** | 15 GB, shared with Gmail and Photos | a Google One plan |
| **Dropbox** | 2 GB | a Dropbox plan |
| **OneDrive** | 5 GB | a Microsoft 365 plan |

Check the service's own price page; these change. Google Drive, Dropbox and OneDrive only use Dishstash's own folder: **Dishstash** in Google Drive, **Apps/<the sign-in app's name>** in Dropbox and OneDrive.

## Backblaze, Cloudflare R2 or other S3 storage (admin)

1. **Backblaze:** create a *private* bucket, then under **Application Keys** add a key for that bucket with **Read and Write**. The address is the **Endpoint** shown with the bucket, for example `s3.us-west-004.backblazeb2.com`.
   **Cloudflare R2:** create a bucket, then an R2 API token with **Object Read & Write** for it. The address is the S3 address Cloudflare shows, ending in `r2.cloudflarestorage.com`.
2. In Settings → Storage pick the service, then type the address, the bucket, the key ID and the secret key.
3. Tap **Test and connect**. The server writes a small test file, reads it back and deletes it; only then is the connection saved. The secret key stays on the server; the app shows only its last four characters.
4. Switch on **Keep new videos and photos in the cloud**.

## Google Drive, Dropbox and OneDrive

People connect these by signing in on the service's own page, in the browser. Before anyone can (the admin included), **the server needs its own sign-in app for each service**: a one-time setup by the admin, about five minutes each, on a computer. Your server needs its **https address** (the one the app uses away from home, see [Install the server](Install-the-server#using-the-app-away-from-home)): the services only send people back to an https address.

In the app: Settings → Storage → **Sign-in apps** → the service. It shows these steps with your server's own address to come back to (**Copy the address to come back to**); paste the two values it ends with and tap **Save**.

**Google Drive**
1. Open console.cloud.google.com and make a project (any name, such as Dishstash).
2. APIs & Services → Library: turn on the **Google Drive API**.
3. Google Auth Platform → **Branding**: the app name and your email. Under **App domain**: the home page is your server's address (such as `https://recipes.yourdomain.com`) and the privacy policy is that address with `/privacy` on the end; every Dishstash server has both pages. Under **Authorized domains** add your domain (`yourdomain.com`), and under **Developer contact** your email. Save. Google won't let you publish without the home page and privacy policy.
   **Audience**: External, then **Publish app**, so it is *In production*. In *Testing*, Google signs Dishstash out every 7 days.
4. **Data access** → Add or remove scopes: add `…/auth/drive.file` (only the files Dishstash makes; Google doesn't need to review it).
5. **Clients** → Create client → Web application. Under **Authorized redirect URIs** add the address to come back to.
6. Copy the **Client ID** and the **Client secret** into Dishstash.

**Dropbox**
1. Open dropbox.com/developers/apps → **Create app** → Scoped access → **App folder**, and give it a name nobody has used (such as *Dishstash Sam*).
2. **Permissions**: tick `files.content.write` and `files.content.read`, then Submit.
3. **Settings** → Redirect URIs: add the address to come back to.
4. **Settings** → Development users: **Enable additional users**, so other people on your server can connect too (up to 500).
5. Copy the **App key** and the **App secret** into Dishstash.

**OneDrive**
1. Open entra.microsoft.com → App registrations → **New registration**. Supported account types: *accounts in any organizational directory and personal Microsoft accounts*. Redirect URI: **Web**, the address to come back to.
2. **API permissions** → Add a permission → Microsoft Graph → Delegated: `Files.ReadWrite.AppFolder`, `User.Read` and `offline_access`.
3. **Certificates & secrets** → New client secret, and copy its **Value**. It lasts up to 24 months: make a new one before it runs out and save it in Dishstash again.
4. Copy the **Application (client) ID** and the secret's Value into Dishstash.

Then:
- **For the server** (admin): Settings → Storage → pick the service → **Connect**, sign in with the account that should keep everyone's videos and photos, come back to the app, and switch on **Keep new videos and photos in the cloud**.
- **For yourself** (anyone): Settings → **My storage** → **Connect** the service, sign in, and come back. If the page asks whether to connect this account to your Dishstash, check the name and tap **Connect**. New videos and photos of your recipes go there straight away; **Move my videos and photos on the server** sends up the ones already saved.

Dishstash keeps only a lasting sign-in for each account (never your password), on the server, and never in backups. To stop it, disconnect in the app, or remove Dishstash's access in your Google, Dropbox or Microsoft account settings.

## How it works

- A new video or photo is saved on the server first, then moved up in the background, and the server's copy is removed. It goes to the recipe owner's own storage when they have one switched on, otherwise to the server's.
- The app plays videos and shows photos straight from the cloud, through links that stop working after a few hours (six for S3 storage, four for Dropbox, about one for OneDrive). Google Drive has no such links: its videos and photos pass through the server. Nobody can open the storage without the keys or the sign-in.
- Deleting a recipe deletes its video and photo from the cloud too. **Remove video** on a recipe's ⋮ menu frees the space and keeps the recipe.
- **Move … to the cloud** sends up everything already saved. **Bring everything back to the server** brings it all down and empties the storage. Disconnecting is only possible once nothing is left there.
- When the admin deletes a person, their own storage is emptied of Dishstash's files (anything someone else still uses comes back to the server first).
- Server backups go to the server's storage too ([Backups](Backups)), whichever kind it is.

## The limit

**Limit** (10 GB unless you change it) is the most Dishstash will ever put in the server's cloud storage, so it never charges more than you chose:

- At 80% the admin sees a warning under Settings → Storage.
- When the next file wouldn't fit, it stays on the server instead, and the warning says the cloud is full.
- Free space with **Remove video** on recipes you don't need the video for, raise the limit, or bring files back.

The storage service keeps working past its free amount and charges the card on the account. Backblaze can also stop at a spending cap you set (Caps & Alerts), and Cloudflare can email you when spending passes an amount (budget alerts). Google Drive's free 15 GB is shared with Gmail and Google Photos, so set the limit below what the account has free.

### A limit for your own storage

Anyone can set a limit for their own Google Drive, Dropbox or OneDrive: Settings → **My storage** → **Limit**. Type the most, in GB, Dishstash may put there (type `0` for no limit). With no limit, the account's own space is the limit. Past it, new videos and photos of your recipes stay on the server, and My storage says the limit is reached.
