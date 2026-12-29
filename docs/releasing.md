# Before every release

1. **Version:** `app/pubspec.yaml`, with both numbers one higher.
2. **Changelog:** a new section on top of `CHANGELOG.md`, in words anyone understands.
3. **Guide:** every page in `wiki/` that tells about something that changed: what it does, where to tap, the messages people can get
   (the table of common problems) and the pictures. The app and the web page show the same pages under Settings → Guide, and the
   wiki is published from them. Then the version at the end of `wiki/Home.md`.
4. **Front page:** `README.md`: the features, the pictures and the settings. Then the version on its last line.

`.github/scripts/release-check.sh` looks at all four. The app isn't built or released, and the server's tests fail, until they
have the new version.
