P=com.arminichi.dishstash; mkdir -p /tmp/shots
v() { adb shell dumpsys package $P | grep -m1 versionCode | tr -d '\r'; }
shot() { adb exec-out screencap -p > /tmp/shots/$1.png; }
adb root; sleep 4; adb wait-for-device
adb install -r /tmp/apks/75.apk; adb shell am start -n $P/.MainActivity; sleep 15; shot 1_open; echo "== first: $(v)"
place() {
  D=/data/user/0/$P; O=$(adb shell stat -c %u $D | tr -d '\r')
  adb shell mkdir -p $D/no_backup/update $D/shared_prefs
  adb push /tmp/apks/76.apk $D/no_backup/update/Dishstash-1.76.0.apk >/dev/null
  printf '<?xml version="1.0" encoding="utf-8" standalone="yes" ?>\n<map><string name="later">%s</string></map>\n' $D/no_backup/update/Dishstash-1.76.0.apk > /tmp/update.xml
  adb shell am force-stop $P; adb push /tmp/update.xml $D/shared_prefs/update.xml >/dev/null
  adb shell "chown -R $O:$O $D/no_backup $D/shared_prefs; restorecon -R $D"
}
later() { adb shell am broadcast -n $P/.UpdateReceiver -a com.arminichi.dishstash.UPDATE_LATER --include-stopped-packages; }
adb logcat -c
echo "== not allowed: nothing may happen"; place; later; sleep 15; echo "$(v)"
echo "== allowed, by itself, app left"; adb shell appops set $P REQUEST_INSTALL_PACKAGES allow; place; adb shell input keyevent HOME; later; sleep 40; echo "after: $(v)"
shot 2_after
adb shell ls -l /data/user/0/$P/no_backup /data/user/0/$P/no_backup/update; adb shell cat /data/user/0/$P/shared_prefs/update.xml
adb shell am start -n $P/.MainActivity; sleep 12; shot 3_new
adb logcat -d | grep -i "dishstash\|PackageInstaller\|AndroidRuntime" | grep -v "chatty" | tail -60
adb shell dumpsys package $P | grep -i "installer\|versionName\|firstInstall\|lastUpdate"
echo "##### looking for updates with the app closed"
mkdir -p /tmp/web/api; echo '{"ok":true,"app":"dishstash","version":"1.99.0-abc"}' > /tmp/web/api/health; echo '{"latest":"2.0.0","soon":""}' > /tmp/web/api/update
(cd /tmp/web && python3 -m http.server 8499 > /tmp/web.log 2>&1 &) ; sleep 2
adb uninstall $P; adb install /tmp/apks/75.apk; [ "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" -ge 33 ] && adb shell pm grant $P android.permission.POST_NOTIFICATIONS
adb shell am start -n $P/.MainActivity; sleep 10
D=/data/user/0/$P; O=$(adb shell stat -c %u $D | tr -d '\r')
watch() { # mode
  adb shell am force-stop $P
  printf '<?xml version="1.0" encoding="utf-8" standalone="yes" ?>\n<map><string name="server">http://10.0.2.2:8499</string><string name="mode">%s</string><boolean name="admin" value="true" /></map>\n' $1 > /tmp/w.xml
  adb push /tmp/w.xml $D/shared_prefs/update_watch.xml >/dev/null; adb shell "chown -R $O:$O $D/shared_prefs; restorecon -R $D"
  adb shell am broadcast -n $P/.UpdateReceiver -a android.intent.action.MY_PACKAGE_REPLACED --include-stopped-packages >/dev/null; sleep 3
  adb shell dumpsys jobscheduler $P | grep -m2 -i "UpdateJob"
  adb shell cmd jobscheduler run -f $P 4100; sleep ${2:-15}
  echo "== $1:"; adb shell cat $D/shared_prefs/update_watch.xml; adb shell dumpsys notification --noredact | grep -E "android.title=|android.text=" | sort -u; echo "version $(v)"
}
echo '{"ok":true,"app":"dishstash","version":"1.42.0-abc"}' > /tmp/web/api/health; watch tell   # the server is up to date
echo '{"ok":true,"app":"dishstash","version":"1.99.0-abc"}' > /tmp/web/api/health; watch tell
shot 4_told; adb shell cmd statusbar expand-notifications; sleep 3; shot 5_message; adb shell cmd statusbar collapse
watch download 25   # there is no 1.99.0 on GitHub: it says so and tells
adb shell mkdir -p $D/no_backup/update; adb push /tmp/apks/76.apk $D/no_backup/update/Dishstash-1.99.0.apk >/dev/null; adb shell "chown -R $O:$O $D/no_backup; restorecon -R $D"
watch download
adb shell appops set $P REQUEST_INSTALL_PACKAGES allow; adb shell input keyevent HOME; watch install 40
cat /tmp/web.log | tail -12
adb shell cmd statusbar expand-notifications; sleep 3; shot 6_installed
adb logcat -d | grep -A12 "FATAL EXCEPTION" | head -40
