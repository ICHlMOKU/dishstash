Recipe videos and photos are kept on your server. The admin can keep them in **cloud storage** instead: Settings → **Storage**. The recipes themselves always stay on the server.

## Which storage

Anything that works like Amazon S3:

| Storage | Free | After that |
| --- | --- | --- |
| **Backblaze B2** | the first 10 GB | about US$0.007 per GB a month |
| **Cloudflare R2** | 10 GB a month | about US$0.015 per GB a month |
| **Other** (Wasabi, MinIO, Amazon S3…) | depends | depends |

Check the service's own price page; these change.

## Connect

1. **Backblaze:** create a *private* bucket, then under **Application Keys** add a key for that bucket with **Read and Write**. The address is the **Endpoint** shown with the bucket, for example `s3.us-west-004.backblazeb2.com`.
   **Cloudflare R2:** create a bucket, then an R2 API token with **Object Read & Write** for it. The address is the S3 address Cloudflare shows, ending in `r2.cloudflarestorage.com`.
2. In Settings → Storage pick the service, then type the address, the bucket, the key ID and the secret key.
3. Tap **Test and connect**. The server writes a small test file, reads it back and deletes it; only then is the connection saved. The secret key stays on the server; the app shows only its last four characters.
4. Switch on **Keep new videos and photos in the cloud**.

## How it works

- A new video or photo is saved on the server first, then moved up in the background, and the server's copy is removed.
- The app plays videos and shows photos straight from the cloud, through links that stop working after six hours. Nobody can list or open the bucket without the keys.
- Deleting a recipe deletes its video and photo from the cloud too. **Remove video** on a recipe's ⋮ menu frees the space and keeps the recipe.
- **Move what is on the server to the cloud** sends up everything already saved. **Bring everything back to the server** brings it all down and empties the bucket. Disconnecting is only possible once nothing is left in the cloud.

## The limit

**Limit** (10 GB unless you change it) is the most Dishstash will ever put in the cloud, so it never charges more than you chose:

- At 80% the admin sees a warning under Settings → Storage.
- When the next file wouldn't fit, it stays on the server instead, and the warning says the cloud is full.
- Free space with **Remove video** on recipes you don't need the video for, raise the limit, or bring files back.

The storage service keeps working past its free amount and charges the card on the account. Backblaze can also stop at a spending cap you set (Caps & Alerts), and Cloudflare can email you when spending passes an amount (budget alerts).
