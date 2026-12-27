#!/usr/bin/env bash
# The app's own release signing key.
#
# The key is made once, here in GitHub Actions, the first time the SIGNING_PASSPHRASE secret exists. It is kept
# in the repository only encrypted with that passphrase (app/android/release-key.p12.enc: AES-256, PBKDF2 with
# 600,000 rounds; the keystore inside is itself locked with the same passphrase), and its certificate's
# fingerprint is kept next to it (app/android/release-certificate.txt), so every build can check it signed with
# the right key. Nobody sees the key: the passphrase lives only in the GitHub secret and in the owner's
# password manager. Losing the passphrase means a new key, and every phone reinstalling once.
#
# Without the secret the build falls back to the build machine's throwaway debug key and says so.
set -euo pipefail

ENC=android/release-key.p12.enc
CERT=android/release-certificate.txt
KEYSTORE="$RUNNER_TEMP/release-key.p12"

if [ -z "${SIGNING_PASSPHRASE:-}" ]; then
  echo "::warning title=No release key::The SIGNING_PASSPHRASE secret isn't set, so this APK is signed with a throwaway debug key and won't be published. Add the secret (see the wiki: Install the app) to sign with the app's own key."
  exit 0
fi
if [ "${#SIGNING_PASSPHRASE}" -lt 20 ]; then
  echo "::error title=Passphrase too short::SIGNING_PASSPHRASE must be at least 20 characters: the encrypted key is public."
  exit 1
fi

if [ ! -f "$ENC" ]; then
  echo "Making the app's release key (once)"
  keytool -genkeypair -noprompt -keystore "$KEYSTORE" -storetype PKCS12 -alias dishstash \
    -keyalg RSA -keysize 4096 -validity 36500 \
    -dname "CN=Dishstash, O=ICHlMOKU" \
    -storepass:env SIGNING_PASSPHRASE -keypass:env SIGNING_PASSPHRASE
  openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -in "$KEYSTORE" -out "$ENC" -pass env:SIGNING_PASSPHRASE
  keytool -list -v -keystore "$KEYSTORE" -storetype PKCS12 -storepass:env SIGNING_PASSPHRASE -alias dishstash \
    | sed -n 's/^[[:space:]]*SHA256: *//p' | head -1 | tr -d ':' | tr 'a-f' 'A-F' > "$CERT"
  test -s "$CERT"
  git config user.name "github-actions"
  git config user.email "github-actions@users.noreply.github.com"
  git add "$ENC" "$CERT"
  git commit -q -m "The app's release signing key (encrypted) and its certificate fingerprint"
  git push -q origin HEAD:main
else
  openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -in "$ENC" -out "$KEYSTORE" -pass env:SIGNING_PASSPHRASE
fi
chmod 600 "$KEYSTORE"
echo "DISHSTASH_KEYSTORE=$KEYSTORE" >> "$GITHUB_ENV"
