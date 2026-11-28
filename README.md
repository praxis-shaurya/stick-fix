# stick-fix

**Software correction for analog stick drift on XInput controllers (Windows).**

Your stick is drifting and you can't open the controller right now. `stick-fix` reads your real controller, re-centres and rescales the left stick, and passes a corrected virtual Xbox 360 controller to your games. Buttons, triggers and the right stick pass through unchanged.

It's a stopgap, not a cure. See [Limitations](#limitations).

---

## The problem

On a healthy controller the left stick rests at `(0, 0)` and reaches `±1.0` on each axis. On mine, the resting point was:

| Session | X | Y |
|---|---|---|
| 1 | -0.03 | **-0.45** |
| 2 | 0.01 | **+0.49** |
| 3 | -0.16 | **+0.49** |
| 4 | **+0.45** | **-0.38** |

Pushing the stick fully up read `0` instead of `-1`, so the whole axis had shifted by about half its range. The resting point also jumped between sessions, on both axes at once.

The usual fix is a bigger **deadzone**, but that doesn't work here. A deadzone of 0.5 would throw away half the stick's travel and still leave the offset in place.

### Likely cause

Analog sticks use two potentiometers, one per axis. Each pot outputs a voltage between ground and VCC, and the controller converts it into a position. When **both axes jump together**, the pots themselves probably aren't worn out. More likely, the **shared power or ground connection** feeding both of them has a cracked solder joint or a loose connector. That shifts the reference voltage, which moves the whole range of both axes.

## How it works

```
real controller ──XInput──▶ stick_fix.py ──ViGEmBus──▶ virtual Xbox 360 pad ──▶ game
       │                        │
       └── hidden by HidHide ───┘  (games see only the corrected pad)
```

1. **Calibrate.** The script records where the stick rests and how far it travels in each direction. The calibration is saved to `stick_cal.json`.
2. **Correct.** For each axis, both halves of the travel are scaled separately around the measured centre:

   ```
   if raw >= centre:  out = (raw - centre) / (max - centre)
   else:              out = (raw - centre) / (centre - min)
   ```

   This produces `-1 … 0 … +1` even when the centre is far from zero and each side has a different amount of travel.
3. **Deadzone.** A small radial deadzone (0.06 by default) is applied *after* correction, so it only removes noise, not real input.
4. **Re-centre on the fly.** Because the offset moves around, the script re-measures the centre at startup. During play, you can also hold **Back + Start for 1 second** with the stick released to re-centre. The saved range shifts by the same amount.

## Requirements

- Windows 10/11
- Python 3.9+
- An XInput controller (Xbox-style or generic "xinput" pad)
- [vgamepad](https://github.com/yannbouteiller/vgamepad), which installs the **ViGEmBus** driver
- [HidHide](https://github.com/nefarius/HidHide), which hides the real controller from games

## Setup

```bash
git clone https://github.com/praxis-shaurya/stick-fix.git
cd stick-fix
pip install vgamepad
```

**Configure HidHide:**

1. Find the python.exe your scripts use:
   ```bash
   python -c "import sys; print(sys.executable)"
   ```
2. In the HidHide configuration client, go to **Applications**, click **+**, and add that `python.exe`.
   - Microsoft Store Python lives under `WindowsApps` and is hard to whitelist. Use the python.org installer instead.
3. Go to **Devices**, tick your physical controller, and tick **Enable device hiding**.
4. Unplug and replug the controller.

## Usage

```bash
python stick_fix.py --calibrate   # first run: follow the prompts
python stick_fix.py               # every time after
python stick_fix.py --slot 1      # if the real controller isn't in XInput slot 0
```

Calibration has two steps:
1. Let go of the stick and press Enter. This records the rest position.
2. Press Enter, then roll the stick in full circles against the edge for 6 seconds. This records the range.

**During play:** if the stick starts drifting, release it and hold **Back + Start** for 1 second.

Press **Ctrl+C** to stop. The virtual controller disappears when the script exits.

### Checking it works

Open a gamepad tester (for example, hardwaretester.com/gamepad) while the script runs. It should show one controller, the virtual one, with the left stick resting near `(0, 0)` and reaching the edges in every direction.

## Limitations

- **This doesn't fix the hardware.** If the offset is caused by a failing solder joint, it will keep changing and probably get worse. The real fix is to reflow the stick module's pins or replace the module. Hall-effect replacement modules don't use potentiometers and don't drift this way.
- **Lost travel can't be recovered.** If the stick rests far off-centre, one side has less physical travel. Scaling still reaches ±1, but with lower resolution on that side. If a direction barely moves at all, calibration prints a warning.
- **Only the left stick is corrected.** The right stick passes through unchanged. Extending the script is straightforward.
- **Back + Start also reaches the game** and may open a menu.
- **No rumble passthrough** yet.
- **ViGEmBus is no longer actively developed** by its author. It still works on current Windows, but future Windows updates could break it.

## Possible improvements

- [ ] Correct both sticks (and triggers)
- [ ] Forward rumble from the virtual pad back to the real one
- [ ] Auto-detect when the rest point moves (for example, the stick is idle but the reading has shifted)
- [ ] A small GUI showing raw and corrected positions live
- [ ] Package as a single `.exe`

Pull requests are welcome.

## Acknowledgements

- [ViGEmBus / HidHide](https://github.com/nefarius) by Benjamin Höglinger-Stelzer (Nefarius)
- [vgamepad](https://github.com/yannbouteiller/vgamepad) by Yann Bouteiller

## License

[MIT](LICENSE)
