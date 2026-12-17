# Install the app and connect

## Install

On your Android phone, open the [Releases page](https://github.com/ICHlMOKU/dishstash/releases/latest), download `Dishstash-<version>.apk` and tap it. Android asks once to allow installing from your browser; allow it.

## Connect to your server

1. Open Dishstash and type your server's address: a domain such as `recipes.yourdomain.com`, or a home address such as `192.168.1.20:8484`. A domain gets `https://` in front by itself, a home address gets `http://`.
2. Tap **Test**. Green means Dishstash answered, and shows its version. Red says what's wrong:
   - *Can't find …*: the name doesn't exist yet or is misspelled, or the phone is offline.
   - *… was found, but nothing answered on port …*: wrong port, or the container isn't running.
   - *… secure (https) connection failed*: for an address on your home network, type `http://` in front.
   - *Something answered …, but it isn't Dishstash*: the port or the domain points at another app.
   - *… works, but the server behind it didn't answer (error 502/530…)*: your tunnel or proxy is up but can't reach the container.
3. Tap **Connect**. On a new server, make the first account: it becomes the **admin**. On a server that already has people, sign in.

To switch servers later: Settings → **Use a different server**.

**Next, switch on an AI.** Dishstash works best with one: Settings → **Smart import** (see [Smart import and the AIs](smart-import.md)). Without one, it reads recipe websites and well-laid-out captions only.

## Update the app

Download the newer APK from the Releases page and install it over the old one. Your recipes are on the server, so nothing is lost. Settings → About shows the app's version.
