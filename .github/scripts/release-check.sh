#!/usr/bin/env bash
# No release goes out before its changelog, guide and front page were gone through. The app's build runs this first, and
# so do the server's tests. What to go through is in docs/releasing.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
version="$(sed -n 's/^version: *\([^+]*\).*/\1/p' app/pubspec.yaml)"
missing=0
need() { # file, the text it must have, what to do
  if ! grep -qF -- "$2" "$1"; then echo "$1 isn't ready for $version: $3"; missing=1; fi
}
[ "$(grep -m1 -o '^## \[[^]]*\]' CHANGELOG.md)" = "## [$version]" ] || { echo "CHANGELOG.md doesn't start with $version: write what changed."; missing=1; }
need wiki/Home.md "This guide is for Dishstash $version." "bring the pages in wiki/ up to date (the app and the web page show them too), then change the version at its end."
need README.md "<!-- gone through for $version -->" "bring the features, the pictures and the settings up to date, then change the version on its last line."
# with the version in its address, GitHub can't go on showing an older picture of it
need README.md "badge/version-v$version-" "change the version in the badge at its top."
[ "$missing" = 0 ] && echo "The changelog, the guide and the front page are ready for $version."
exit "$missing"
