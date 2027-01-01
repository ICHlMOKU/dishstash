P=com.arminichi.dishstash; mkdir -p /tmp/shots; export GITHUB_WORKSPACE=$PWD
shot() { adb exec-out screencap -p > /tmp/shots/$1.png; }
dump() { adb shell uiautomator dump /sdcard/d.xml >/dev/null 2>&1; adb shell cat /sdcard/d.xml; }
tap() { # part of a text or description
  dump > /tmp/d.xml; python3 - "$1" <<'PY' > /tmp/xy
import re,sys
import xml.etree.ElementTree as E
t=open('/tmp/d.xml',encoding='utf-8',errors='replace').read(); t=t[t.find('<?xml'):t.rfind('>')+1]
best=None
for n in E.fromstring(t).iter('node') if t else []:
    said=(n.get('text','')+'|'+n.get('content-desc','')).lower()
    if sys.argv[1].lower() in said and (best is None or len(said)<best[0]): best=(len(said),n.get('bounds'))
if best: a,b,c,d=map(int,re.findall(r'\d+',best[1])); print((a+c)//2,(b+d)//2)
PY
  if [ -s /tmp/xy ]; then adb shell input tap $(cat /tmp/xy); echo "tapped $1"; else echo "!! no $1"; fi; sleep ${2:-3}; }
says() { adb shell dumpsys notification --noredact | grep -E "android.title=|android.text=|^ *\[[0-9]\] \"" | grep -iv "usb\|null" | sort -u | head -20; }
adb root; sleep 4; adb wait-for-device
export DISHSTASH_DATA=/tmp/data DISHSTASH_SETUP_CODE=ABCD-1234; mkdir -p /tmp/data
(cd server && exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8484 > /tmp/shots/server.log 2>&1 < /dev/null) &
S=$!; trap "kill $S" EXIT; sleep 8; python3 .github/seed.py || exit 1; . /tmp/ids.sh
adb install /tmp/apks/79.apk; [ "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" -ge 33 ] && adb shell pm grant $P android.permission.POST_NOTIFICATIONS
adb shell am start -n $P/.MainActivity >/dev/null; sleep 12; adb shell am force-stop $P
D=/data/user/0/$P; O=$(adb shell stat -c %u $D | tr -d '\r')
adb push /tmp/prefs.xml $D/shared_prefs/FlutterSharedPreferences.xml >/dev/null; adb shell "chown -R $O:$O $D/shared_prefs; restorecon -R $D"
adb shell am start -n $P/.MainActivity >/dev/null; sleep 14; dump >/dev/null; sleep 2; shot 1_home; tap "Wait" 3; tap "Got it" 3; shot 1b_home
echo "== widget"; adb shell input tap 972 212; sleep 4; adb shell input swipe 500 1600 500 700 600; sleep 3; shot 2_settings; tap "Home Screen widget" 5; shot 3_add; dump | grep -o 'text="[^"]*"' | sort -u | head; tap "Add to home" 4; tap "Add automatically" 4
adb shell input keyevent HOME; sleep 6; shot 4_widget; adb shell input swipe 900 1000 100 1000 300; sleep 3; shot 4b_widget
adb shell dumpsys appwidget | grep -i dishstash | head -5
echo "== the list changes, the app is opened and left"
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"text":"saffron"}' http://127.0.0.1:8484/api/lists/$LIST/items >/dev/null
adb shell am start -n $P/.MainActivity >/dev/null; sleep 5; adb shell input keyevent HOME; sleep 7; shot 5_widget
dump | grep -o 'text="[^"]*"' | sort -u | head -40
adb shell cmd uimode night yes; sleep 5; shot 5b_dark; adb shell cmd uimode night no
echo "== sign out empties it"; adb shell am start -n $P/.MainActivity >/dev/null; sleep 4; adb shell input tap 972 212; sleep 4; tap "Sign out" 3; tap "Sign out" 5; shot 6_out; adb shell input keyevent HOME; sleep 6; shot 7_signed_out
adb logcat -d | grep -A14 "FATAL EXCEPTION" | head -60
echo "== end"
python3 -m pip install -q pillow; python3 - <<'PY'
import glob,io,base64,textwrap
from PIL import Image
for f in sorted(glob.glob('/tmp/shots/*.png')):
    try: i=Image.open(f).convert('RGB')
    except Exception as e: print('bad',f,e); continue
    i.thumbnail((430,960)); o=io.BytesIO(); i.save(o,'JPEG',quality=60)
    print('@@SHOT',f.split('/')[-1][:-4])
    for l in textwrap.wrap(base64.b64encode(o.getvalue()).decode(),2000): print('@@'+l)
    print('@@END')
PY
