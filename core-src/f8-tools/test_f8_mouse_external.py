"""Offline tests for termux-bin/f8-mouse-external: python3 -B core-src/f8-tools/test_f8_mouse_external.py"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "termux-bin", "f8-mouse-external")
UID = "local:4613343222092698389"

# Fake adb: `dumpsys input` is rendered from $FAKE_DIR/devices (id|reader id|classes|descriptor|name) and the
# descriptors bound so far; `service call` binds one unless it is in $FAKE_REFUSE. It drains stdin as adb shell does.
ADB = r'''#!/bin/bash
echo "$*" >> "$FAKE_DIR/calls.log"
case "$*" in
*"getprop ro.build.version.sdk"*) echo "${FAKE_SDK:-37}" ;;
*"service call input"*)
    cat > /dev/null
    while [ "$1" != s16 ]; do shift; done
    case " $FAKE_REFUSE " in *" $2 "*) echo "java.lang.SecurityException" ;; *) echo "$2 $4" >> "$FAKE_DIR/bound" ;; esac ;;
*"dumpsys input"*)
    echo "Event Hub State:"; echo "  Devices:"
    while IFS='|' read -r id rid classes desc name; do
        printf '    %s: %s\n      Classes: %s\n      Descriptor: %s\n' "$id" "$name" "$classes" "$desc"
    done < "$FAKE_DIR/devices"
    echo; echo "Input Reader State (Nums of device: 9):"
    while IFS='|' read -r id rid classes desc name; do
        u=$(sed -n "s/^$desc //p" "$FAKE_DIR/bound" 2>/dev/null | tail -n 1)
        printf '  Device %s: %s\n    EventHub Devices: [ %s ] \n    AssociatedDisplayUniqueIdByDescriptor: %s\n' \
            "$rid" "$name" "$id" "${u:-<none>}"
    done < "$FAKE_DIR/devices"
    [ -n "$FAKE_NO_DISPLAY" ] || echo "        Viewport EXTERNAL: displayId=4, uniqueId=''' + UID + r''', port=21, orientation=0"
    [ -s "$FAKE_DIR/bound" ] && echo "      Pointer Display ID: 4" ;;
esac
exit 0
'''
# "+" stands for the " | " between classes, because "|" separates the fields here.
LOGI = "270|244|KEYBOARD + CURSOR + DPAD + EXTERNAL|aaa1|Logitech M350"
LXD = "261|238|CURSOR + EXTERNAL|bbb2|LXD 2.4G Mouse"
LXD_KEYS = "264|241|KEYBOARD + ALPHAKEY + EXTERNAL|ccc3|LXD 2.4G Mouse"
TOUCH = "1|8|KEYBOARD + TOUCH + TOUCH_MT|ddd4|focaltech_ts"


class MouseTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="f8-mouse-")
        self.addCleanup(shutil.rmtree, self.d)
        self.tool("adb", ADB)
        self.tool("f8-adb-port", "#!/bin/bash\necho 34469\n")
        self.tool("termux-toast", '#!/bin/bash\necho "$1" >> "$FAKE_DIR/toast"\n')
        self.tool("fakeroot", '#!/bin/bash\nexec "$@"\n')

    def tool(self, name, body):
        path = os.path.join(self.d, name)
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, 0o755)

    def read(self, name):
        path = os.path.join(self.d, name)
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return f.read().splitlines()

    def run_script(self, *devices, **env):
        with open(os.path.join(self.d, "devices"), "w") as f:
            f.write("".join(x + "\n" for x in devices))
        e = dict(os.environ, F8_BIN=self.d, FAKE_DIR=self.d, PATH=self.d + ":" + os.environ["PATH"], **env)
        rc = subprocess.run(["sh", SCRIPT], env=e, capture_output=True, text=True, timeout=30).returncode
        return rc, self.read("bound"), self.read("toast")

    def test_binds_every_mouse_and_only_mice(self):
        rc, bound, toast = self.run_script(LOGI, LXD_KEYS, LXD, TOUCH)
        self.assertEqual((rc, bound), (0, ["aaa1 " + UID, "bbb2 " + UID]))
        self.assertEqual(toast, ["F8：2 支滑鼠已綁到外接螢幕：Logitech M350、LXD 2.4G Mouse"])

    def test_any_single_model_works(self):
        rc, bound, _ = self.run_script("9|5|CURSOR + EXTERNAL|eee5|Some New Mouse")
        self.assertEqual((rc, bound), (0, ["eee5 " + UID]))

    def test_refused_mouse_is_named_and_does_not_stop_the_rest(self):
        rc, bound, toast = self.run_script(LOGI, LXD, FAKE_REFUSE="aaa1")
        self.assertEqual((rc, bound), (1, ["bbb2 " + UID]))
        self.assertEqual(toast, ["F8：沒綁到外接螢幕：Logitech M350（已綁：LXD 2.4G Mouse）"])

    def test_no_mouse_or_no_display_binds_nothing(self):
        self.assertEqual(self.run_script(LXD_KEYS, TOUCH)[:2], (1, []))
        self.assertEqual(self.run_script(LOGI, FAKE_NO_DISPLAY="1")[:2], (1, []))

    def test_unknown_sdk_binds_nothing(self):
        self.assertEqual(self.run_script(LOGI, FAKE_SDK="38")[:2], (1, []))


if __name__ == "__main__":
    unittest.main()
