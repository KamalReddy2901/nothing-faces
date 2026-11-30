# Nothing Faces

Six Nothing OS 5.0-style watch faces for the Galaxy Watch 7 (Wear OS 6), written in
Watch Face Format v4. Black canvas, white type, one accent colour (red by default), Geist /
Geist Mono / Geist Pixel Circle (all SIL OFL 1.1).

![All faces, active on top, always-on below](previews/all-faces.png)

| Face | Package | What moves | Always-on (lit %) |
| --- | --- | --- | --- |
| **Orbit** | `app.nothingfaces.orbit` | A 60-position seconds ring glides continuously under a fixed accent dot, with its numerals counter-rotating so they stay upright; dotted minute track; weekday strip; dot-pixel hours and a capsule for minutes that drift with wrist tilt | Hours, minutes, date, sparse ticks (~7 %) |
| **Lunar** | `app.nothingfaces.lunar` | Analog: month ring and 1–31 date ring with today marked; a halftone dot-matrix moon showing the real phase (or a cute dot-matrix penguin that blinks, waddles and waves, and sleeps in always-on); a calm sky of 16 dots with occasional flares and tilt parallax; skeleton hands and a sweeping accent seconds hand; two subdials | Hands, moon outline, dimmed rings (~9 %) |
| **Matrix** | `app.nothingfaces.matrix` | 5×7 dot-matrix numerals over ghost dots; a scan wave rolls down at each new minute; gliding comet seconds ring; Glyph-style capsule bars for steps and battery; dot-matrix weather glyph | Lit dots only, shrunk (~3 %) |
| **Dial** | `app.nothingfaces.dial` | Analog with rotating dials: hour, minute and seconds rings glide under a fixed rectangular window at 12 with one cell per ring; numbers stay upright like Orbit and hand over to the window's readout as they slide under it | Hour and minute rings, loupe (~4 %) |
| **Glow** | `app.nothingfaces.glow` | Glyph-light analog: hands are lines of glowing dots, the seconds are an accent comet on a ring of ghost dots, a light sweep runs round at every new minute, Glyph strips for steps and battery | Dot hands and 12 hour dots (~2 %) |
| **Movement** | `app.nothingfaces.movement` | Skeleton movement: gears that turn with the time, small seconds on the fourth wheel, a ticking escape wheel, a swinging balance under its bridge, and a mainspring barrel showing battery | Hands, indices, date (~4 %) |

Motion previews: [orbit](previews/orbit-motion.gif), [lunar](previews/lunar-motion.gif), [matrix](previews/matrix-motion.gif), [dial](previews/dial-motion.gif), [glow](previews/glow-motion.gif), [movement](previews/movement-motion.gif).
Each GIF ends with the staggered power-down into always-on (elements fade out one after another
using WFF v4 Variant `duration`/`startOffset`). Previews come from the same model as the XML but are
rendered in a browser, so they approximate the watch.

## Styles

Long-press the face, then Customise:

- **Accent**: Red, Orange, Yellow or White.
- **Orbit**: ring numerals, dot texture, accent in always-on.
- **Lunar**: centre (Moon or Penguin), star flares, accent in always-on.
- **Matrix**: dot texture, accent in always-on.
- **Flavors** (one-tap presets): Signal (red) and Mono (white) on every face, plus Amber on Orbit and Lunar and Glyph (yellow) on Matrix.

## Taps and complications

- Tap the date for Calendar, the battery bar for battery, the heart rate slot for heart rate.
- Slots size themselves to their text (arc pills on Orbit) and draw RANGED_VALUE as accent progress.
- Defaults try Kamal's apps first and fall back to a system provider if they aren't installed:
  - StructuredOnWrist "Now / Next" (Orbit top arc, Lunar top). Needs StructuredOnWrist 0.11.0+.
  - Money Tap "Today" (Orbit lower left, Matrix bottom) and "Remaining" (Lunar left subdial).
  - CraftOnWrist "Pending" (Orbit lower right, Lunar right subdial).
- Matrix shows the weather condition as a 9×9 dot glyph (sun/moon, partly cloudy, cloud, rain,
  storm, snow, fog, wind) with the temperature, and `--°` when weather is unavailable.

## Install on a Galaxy Watch 7

Each face is its own APK (`faces/<name>/build/outputs/apk/release/`). With wireless debugging on
(Settings → Developer options → Wireless debugging):

```sh
adb pair WATCH_IP:PAIRING_PORT        # enter the 6-digit code
adb connect WATCH_IP:DEBUG_PORT
adb -s WATCH_IP:DEBUG_PORT install -r nothing-orbit.apk   # repeat for each face
```

Then long-press the current watch face, scroll to the end and tap **+** to pick one. Always update
with `install -r` and the same release key, or Android refuses the update.

## Layout

```
faces/<name>/        one APK per face (WFF allows one face per package)
shared/res/font/     Geist, Geist Mono, Geist Pixel Circle (OFL, see shared/OFL-Geist.txt)
tools/wff.py         small scene model: emits WFF XML and an SVG preview from one source
tools/build_faces.py all six faces; writes faces/*/src/main/res/raw/watchface.xml
tools/validate.py    checks the XML against the official WFF XSD
tools/render_previews.py  PNG + GIF previews and the picker preview drawable
```

`watchface.xml` is generated: edit `tools/build_faces.py`, then run

```
python3 tools/build_faces.py
python3 tools/validate.py <dir with WFF 4 XSDs>
python3 tools/render_previews.py      # needs Node + Playwright + Pillow
./gradlew assembleRelease
```

minSdk is 36 because WFF v4 needs Wear OS 6. Release signing reads `keystore.properties` at the
repo root (git-ignored). Without it, release builds fall back to the debug key, which can't update
an install signed with the release key.

## Checks run

- All six `watchface.xml` files validate against the official WFF v4 XSD (shipped inside
  Google's `validator-push-cli`).
- Google's validator passes 8 of 10 checks (WFF, memory footprint, manifest, SDK, signature). The
  two it flags are Watch Face Push-only rules (package naming for Push installs, and the
  `classes.dex` AGP always adds), which don't apply to an adb install.
- Installed and running on Kamal's Galaxy Watch 7 (Wear OS 6).
