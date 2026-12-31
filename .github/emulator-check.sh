P=com.arminichi.dishstash; mkdir -p /tmp/shots
v() { adb shell dumpsys package $P | grep -m1 versionCode | tr -d '\r'; }
shot() { adb exec-out screencap -p > /tmp/shots/$1.png; }
adb root; sleep 4; adb wait-for-device
mkdir -p /tmp/web/api; echo '{"latest":"2.0.0","soon":""}' > /tmp/web/api/update
(cd /tmp/web && exec python3 -m http.server 8499 > /tmp/web.log 2>&1 < /dev/null) &
WEB=$!; trap "kill $WEB; pkill -f 'http.server 8499'" EXIT; sleep 2
says() { echo "{\"ok\":true,\"app\":\"dishstash\",\"version\":\"$1-abc\"}" > /tmp/web/api/health; }
adb install /tmp/apks/75.apk; [ "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" -ge 33 ] && adb shell pm grant $P android.permission.POST_NOTIFICATIONS
adb shell am start -n $P/.MainActivity; sleep 12
D=/data/user/0/$P; O=$(adb shell stat -c %u $D | tr -d '\r')
watch() { # mode, seconds
  adb shell am force-stop $P
  printf '<?xml version="1.0" encoding="utf-8" standalone="yes" ?>\n<map><string name="server">http://10.0.2.2:8499</string><string name="mode">%s</string><boolean name="admin" value="true" /></map>\n' $1 > /tmp/w.xml
  adb push /tmp/w.xml $D/shared_prefs/update_watch.xml >/dev/null; adb shell "chown -R $O:$O $D/shared_prefs; restorecon -R $D"
  adb shell am start -n $P/.MainActivity >/dev/null; sleep 8; adb shell input keyevent HOME; sleep 2   # not stopped any more
  adb install -r /tmp/apks/75.apk >/dev/null; sleep 6   # Android tells it that it was replaced, and it plans its looking again
  [ -n "$3" ] && { adb shell mkdir -p $D/no_backup/update; adb push /tmp/apks/76.apk $D/no_backup/update/Dishstash-1.99.0.apk >/dev/null; adb shell "chown -R $O:$O $D/no_backup; restorecon -R $D"; }
  adb shell dumpsys jobscheduler | grep -m3 "UpdateJob.*dishstash\|dishstash.*UpdateJob"
  adb shell cmd jobscheduler run -f $P 4100; sleep $2
  echo "== $1:"; adb shell cat $D/shared_prefs/update_watch.xml | grep -v "<map>\|xml version"; adb shell dumpsys notification --noredact | grep -E "android.title=|android.text=" | grep -i "dishstash\|tap\|server" | sort -u; echo "version $(v)"
}
says 1.42.0; watch tell 12
says 1.99.0; watch tell 12
adb shell cmd statusbar expand-notifications; sleep 3; shot 5_message; adb shell cmd statusbar collapse
watch download 25
watch download 12 there
adb shell appops set $P REQUEST_INSTALL_PACKAGES allow; adb shell input keyevent HOME; watch install 45 there
adb shell cmd statusbar expand-notifications; sleep 3; shot 6_installed
echo "== asked:"; sort /tmp/web.log | cut -d'"' -f2 | sort | uniq -c
adb logcat -d | grep -A12 "FATAL EXCEPTION" | head -40
echo "== end"
