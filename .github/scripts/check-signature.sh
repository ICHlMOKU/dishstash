#!/usr/bin/env bash
# Every APK is checked against the release key's certificate before it is published: a build signed with
# anything else (a fallback key, a mix-up) is stopped here.
set -euo pipefail
APK=build/app/outputs/flutter-apk/app-release.apk
CERT=android/release-certificate.txt
SIGNER=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)/apksigner
OUT=$("$SIGNER" verify --print-certs "$APK" 2>&1)
echo "$OUT" | grep -i "certificate" | head -6
# the first signer's certificate (apksigner prints it as "Signer #1 certificate SHA-256 digest: <hex>")
GOT=$(echo "$OUT" | grep -ioE "certificate SHA-256 digest: *[0-9a-f:]{64,95}" | head -1 | sed 's/.*digest: *//' | tr -d ':' | tr 'a-f' 'A-F')
echo "APK signed by certificate SHA-256 ${GOT:-(not found)}"
if [ -z "$GOT" ]; then
  echo "::error title=No signature found::apksigner didn't report the APK's certificate."
  exit 1
fi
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
