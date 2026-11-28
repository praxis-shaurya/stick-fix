"""
stick_fix.py - corrects left-stick drift/offset in software.

Reads your real XInput controller, re-centres and re-scales the left stick
using a saved calibration, and outputs a corrected virtual Xbox 360
controller (via ViGEmBus). Buttons, triggers and the right stick pass through.

Setup (once):
    pip install vgamepad          # also installs the ViGEmBus driver
    Install HidHide (github.com/nefarius/HidHide), hide your real controller,
    and add python.exe to HidHide's application whitelist.

Usage:
    python stick_fix.py --calibrate   # first run, or whenever it feels off
    python stick_fix.py               # normal use; Ctrl+C to stop
"""

import argparse
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

CAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stick_cal.json")
DEADZONE = 0.06      # after correction; raise a little if it still creeps
POLL_HZ = 250


# ---------- XInput (reading the real controller) ----------

class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", wintypes.WORD),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", XINPUT_GAMEPAD)]


def load_xinput():
    for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            return ctypes.windll.LoadLibrary(name)
        except OSError:
            continue
    sys.exit("Could not load XInput DLL.")


XINPUT = load_xinput()


def read(slot):
    st = XINPUT_STATE()
    if XINPUT.XInputGetState(slot, ctypes.byref(st)) != 0:
        return None
    return st.Gamepad


def connected_slots():
    return [i for i in range(4) if read(i) is not None]


# ---------- Calibration ----------

def sample(slot, seconds):
    xs, ys = [], []
    end = time.time() + seconds
    while time.time() < end:
        g = read(slot)
        if g:
            xs.append(g.sThumbLX)
            ys.append(g.sThumbLY)
        time.sleep(0.005)
    return xs, ys


def calibrate(slot):
    print("\nCALIBRATION")
    input("1) Let go of the left stick completely, then press Enter...")
    xs, ys = sample(slot, 1.5)
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    print(f"   rest position: X={cx:.0f}  Y={cy:.0f}")

    input("2) Press Enter, then rotate the left stick in FULL circles, "
          "pressed against the edge, for 6 seconds...")
    xs, ys = sample(slot, 6)
    cal = {
        "cx": cx, "cy": cy,
        "xmin": min(xs), "xmax": max(xs),
        "ymin": min(ys), "ymax": max(ys),
    }
    for axis in ("x", "y"):
        lo, hi, c = cal[axis + "min"], cal[axis + "max"], cal["c" + axis]
        if hi - c < 2000 or c - lo < 2000:
            print(f"   WARNING: {axis.upper()} axis barely moves on one side "
                  f"(min={lo}, rest={c:.0f}, max={hi}). That direction may "
                  "feel weak - this is the hardware limit.")
    with open(CAL_FILE, "w") as f:
        json.dump(cal, f, indent=2)
    print(f"   saved to {CAL_FILE}\n")
    return cal


COMBO = 0x0010 | 0x0020   # Start | Back


def recentre(slot, cal):
    """Re-measure the rest point and shift the saved range by the same amount."""
    xs, ys = sample(slot, 0.6)
    if not xs:
        return
    ncx, ncy = sum(xs) / len(xs), sum(ys) / len(ys)
    dx, dy = ncx - cal["cx"], ncy - cal["cy"]
    cal["cx"], cal["cy"] = ncx, ncy
    cal["xmin"] = max(-32768, cal["xmin"] + dx)
    cal["xmax"] = min(32767, cal["xmax"] + dx)
    cal["ymin"] = max(-32768, cal["ymin"] + dy)
    cal["ymax"] = min(32767, cal["ymax"] + dy)
    with open(CAL_FILE, "w") as f:
        json.dump(cal, f, indent=2)
    print(f"Re-centred: rest X={ncx:.0f} Y={ncy:.0f}")


def correct(v, c, lo, hi):
    """Map raw value to -1..1 with c as centre, each side scaled separately."""
    if v >= c:
        span = hi - c
        out = (v - c) / span if span > 0 else 0.0
    else:
        span = c - lo
        out = (v - c) / span if span > 0 else 0.0
    return max(-1.0, min(1.0, out))


def apply_deadzone(x, y):
    mag = (x * x + y * y) ** 0.5
    if mag < DEADZONE:
        return 0.0, 0.0
    scale = min(1.0, (mag - DEADZONE) / (1 - DEADZONE)) / mag
    return x * scale, y * scale


# ---------- Main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--slot", type=int, help="XInput slot of the real controller (0-3)")
    args = ap.parse_args()

    slots = connected_slots()
    if not slots:
        sys.exit("No XInput controller found. Is it plugged in, and is python.exe "
                 "whitelisted in HidHide?")
    slot = args.slot if args.slot is not None else slots[0]
    print(f"Using real controller in slot {slot}")

    if args.calibrate or not os.path.exists(CAL_FILE):
        cal = calibrate(slot)
    else:
        with open(CAL_FILE) as f:
            cal = json.load(f)

    if not args.calibrate:
        print("Re-centring: keep your hands off the left stick...")
        time.sleep(0.5)
        recentre(slot, cal)

    import vgamepad as vg  # imported late so the virtual pad takes a later slot
    pad = vg.VX360Gamepad()
    print("Virtual corrected controller running. Ctrl+C to stop.")
    print("If it starts drifting: release the stick, HOLD Back + Start for 1 second.")

    last_packet = None
    combo_since = None
    try:
        while True:
            st = XINPUT_STATE()
            if XINPUT.XInputGetState(slot, ctypes.byref(st)) != 0:
                time.sleep(0.5)
                continue

            # Back + Start held for 1 s -> re-centre
            if (st.Gamepad.wButtons & COMBO) == COMBO:
                if combo_since is None:
                    combo_since = time.time()
                elif time.time() - combo_since > 1.0:
                    recentre(slot, cal)
                    combo_since = None
                    while read(slot) and (read(slot).wButtons & COMBO):
                        time.sleep(0.02)   # wait for release
                    continue
            else:
                combo_since = None

            if st.dwPacketNumber != last_packet:
                last_packet = st.dwPacketNumber
                g = st.Gamepad
                x = correct(g.sThumbLX, cal["cx"], cal["xmin"], cal["xmax"])
                y = correct(g.sThumbLY, cal["cy"], cal["ymin"], cal["ymax"])
                x, y = apply_deadzone(x, y)

                r = pad.report
                r.wButtons = g.wButtons
                r.bLeftTrigger = g.bLeftTrigger
                r.bRightTrigger = g.bRightTrigger
                r.sThumbLX = int(x * 32767)
                r.sThumbLY = int(y * 32767)
                r.sThumbRX = g.sThumbRX
                r.sThumbRY = g.sThumbRY
                pad.update()
            time.sleep(1 / POLL_HZ)
    except KeyboardInterrupt:
        pad.reset()
        pad.update()
        print("\nStopped.")


if __name__ == "__main__":
    main()
