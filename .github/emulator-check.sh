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
