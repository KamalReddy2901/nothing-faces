# Nothing Faces

Three Nothing OS 5.0-style watch faces for Wear OS 5+ (built for the Galaxy Watch 7), written in
Watch Face Format v2. Black canvas, white type, `#D71921` red used once per face, Geist / Geist Mono /
Geist Pixel Circle (all SIL OFL 1.1).

![All faces, active on top, always-on below](previews/all-faces.png)

| Face | Package | What moves | Always-on (lit %) |
| --- | --- | --- | --- |
| **Glyph** | `app.nothingfaces.glyph` | 60-dot ring fills with the seconds, led by a red comet with a fading trail; the dot-pixel hero drifts a few px with wrist tilt | 12 dim hour dots and one dot on the current minute, hero time, dim complication (~8 %) |
| **Micro** | `app.nothingfaces.micro` | Red seconds tick sweeps the bezel; a red dot pulses in time with your live heart rate; steps (left) and battery (right) dot arcs fill up | Hour ticks, date and time only (~5 %) |
| **Matrix** | `app.nothingfaces.matrix` | 5×7 dot-matrix numerals with unlit dots at 14 %; a scan wave rolls down the grid at the top of every minute; the red centre dot blinks each second | Lit dots only, shrunk to 60 % (~3 %) |

Motion previews: [glyph](previews/glyph-motion.gif), [micro](previews/micro-motion.gif), [matrix](previews/matrix-motion.gif).
Previews come from the same model as the XML but are rendered in a browser, so they approximate the watch.

## Taps and complications

- Tap the date on any face to open Calendar. On Micro, tap BPM for heart rate and BATT for battery.
- Every slot accepts SHORT_TEXT and RANGED_VALUE; long-press the face, then Customise, to pick a provider.
- Defaults try your own apps first and fall back to a system provider if they aren't installed:
  - Glyph bottom: Money Tap "Today" (fallback: steps)
  - Micro left: Money Tap "Remaining" (fallback: battery); Micro right: CraftOnWrist "Pending" (fallback: notifications)
  - Matrix top: battery
- StructuredOnWrist has no complication yet; once it has one it can be picked in any slot.

## Layout

```
faces/<name>/        one APK per face (WFF allows one face per package)
shared/res/font/     Geist, Geist Mono, Geist Pixel Circle (OFL, see shared/OFL-Geist.txt)
tools/wff.py         tiny scene model: emits WFF XML and an SVG preview from one source
tools/build_faces.py the three faces; writes faces/*/src/main/res/raw/watchface.xml
tools/validate.py    checks the XML against the official WFF XSD
tools/render_previews.py  PNG + GIF previews and the picker preview drawable
```

`watchface.xml` is generated: edit `tools/build_faces.py`, then run

```
python3 tools/build_faces.py
python3 tools/render_previews.py      # needs Node + Playwright + Pillow
./gradlew assembleRelease
```

Release signing reads `keystore.properties` at the repo root (git-ignored). Without it, release
builds fall back to the debug key, which can't update an install signed with the release key.

## Checks run

- All three `watchface.xml` files validate against the official WFF v2 XSD (shipped inside
  Google's `validator-push-cli`).
- Google's validator passes the WFF, memory-footprint, manifest, SDK and signature checks. It flags
  two Watch Face Push-only rules (package naming for Push installs, and the `classes.dex` AGP always
  adds), which don't apply to a normal adb install.
- Not yet run on a real watch.
