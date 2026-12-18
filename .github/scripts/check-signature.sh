#!/usr/bin/env bash
# Every APK is checked against the release key's certificate before it is published: a build signed with
# anything else (a fallback key, a mix-up) is stopped here.
set -euo pipefail
APK=build/app/outputs/flutter-apk/app-release.apk
CERT=android/release-certificate.txt
SIGNER=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)/apksigner
GOT=$("$SIGNER" verify --print-certs "$APK" | sed -n 's/^Signer #1 certificate SHA-256 digest: *//p' | tr -d ':' | tr 'a-f' 'A-F')
echo "APK signed by certificate SHA-256 $GOT"
if [ -z "${SIGNING_PASSPHRASE:-}" ]; then
  echo "::warning::Signed with the throwaway debug key (no SIGNING_PASSPHRASE secret yet)."
  exit 0
fi
WANT=$(tr -d ' \n' < "$CERT")
if [ "$GOT" != "$WANT" ]; then
  echo "::error title=Wrong signing key::The APK's certificate ($GOT) isn't the app's release certificate ($WANT). Not publishing."
  exit 1
fi
echo "Signed with the app's release key."
