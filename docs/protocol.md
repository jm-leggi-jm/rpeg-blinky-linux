# RPEG x Brook encoder — LED protocol (recovered from RPEGBlinky 2.88)

Status: **read in decompiled C# (ILSpy), not yet observed on hardware.** Every
item cites the file it came from under `analysis/decomp/RPEGBlinky.exe/`.
Items marked *inferred* are my reading of intent, not something the code states.

## Finding the board  (BrookDevice.cs, `OpenAll`)

| Thing | Value |
|---|---|
| Transport | USB HID, vendor-defined interface |
| Normal mode | VID `0C12`, PID `01F3` or `01F4` |
| Bootloader | VID `0416`, PID `A316` — **never write to this** |
| Interface filter | HID caps: Usage = 0, input report length 65, output report length 65 |
| Players | One HID interface per player (1–4); each answers the identity command with its player number |

## Framing

Windows buffers are 65 bytes: byte 0 is the HID report ID (always 0), bytes 1–64
are the payload. Offsets below are **Windows offsets** as they appear in the code.

**Linux hidraw note (inferred from how hidraw treats unnumbered reports):** write
65 bytes with a leading 0; reads return 64 bytes with no leading 0, so a reply's
Windows offset *n* is hidraw offset *n − 1*. To be confirmed at the cabinet.

Request: `[1]=command, [4]=count`, rest zero. Reply echoes the command in `[1]`.
Timeout 800 ms; unrelated reports are skipped until one matches. (BrookDevice.cs)

## Commands

| Cmd `[1]` | Direction | Meaning | Source |
|---|---|---|---|
| `0x00` | read, count 0 | Identity. Reply `[2]=4`, `[5]`=player 1–4 | Lighting.cs |
| `0x01` | read, count 1 | Settings. Reply `[2]=4`, `[4]=1`, payload `[5..12]` | RpegTemporaryLighting.cs |
| `0x81` | write | Settings. `[2]=4`, `[4]=1`, payload `[5..12]` copied from a fresh read, then changed | RpegTemporaryLighting.cs |
| `0x20\|slot` | read, count 1 | LED slot (0–31). Reply `[2]=12`, `[4]=1`, `[5]=slot` | BrookDevice.cs `ReadLed` |
| `0xA0\|slot` | write | LED slot: the read reply sent back with `[1]` changed and new colors | Lighting.cs |
| `0x40\|pin` | read, count 1 | Input pin assignment. Reply `[2]=12`, `[5]=pin` | RpegKeyboardRuntime.cs |
| `0xC0\|pin` | write | Input pin assignment | RpegKeyboardRuntime.cs |
| `0x60` | — | Live pin/press feed (Palette Editor only) | Palette Editor RpegPinFeed.cs |
| `0x80` | write | **Save to board memory**: `[2]=4`, `[4]=1`, `[7]=3` | Palette Editor RpegBoardAttractSettings.cs `BuildSaveReport` |

Pattern: bit 7 set = write, clear = read.

On the `0x80` frame `[7]` is the operation (3 = save, 2 = recall, per RpegBoardDefaults.cs),
not the brightness setting that sits at `[7]` of the settings payload.

### Settings payload

| Offset | Meaning | Evidence |
|---|---|---|
| `[5]` | Lighting activity / press mode (values 1 and 2 are written) | WriteMode callers |
| `[6]` | Number of LED slots (≤ 32) | Lighting.cs |
| `[7]` | Brightness. Range unknown; 0 is treated as "lights off" by the Palette Editor. Read on hardware 2026-12-13: 255 on players 1 and 2. Writing it is untested on hardware | Palette Editor RpegBoardDefaults.cs `SettingNames`; BoardLighting.cs |
| `[8]` high nibble | Input mode, 0–2 (0 is required for XInput reconnect; 1 for keyboard) | RpegKeyboardRuntime.cs, RpegXInputReconnect.cs |
| `[11]` | Idle/attract effect | RpegIdleModeRuntime.cs |
| `[12]` | Idle delay | RpegIdleModeRuntime.cs |

### LED slot payload

| Offset | Meaning |
|---|---|
| `[5]` | Slot index |
| `[6]` | Button id the slot is wired to (see table below) |
| `[9..11]` | R, G, B |
| `[13..15]` | R, G, B again — RPEGBlinky always writes the same color to both |

*Corrected:* the two triples are not released/pressed colors. Palette Editor
`BoardLighting.cs:361` picks offset 9 in keyboard input mode and 13 in Xbox input mode
(`int num3 = (flag ? 9 : 13)`), so each triple belongs to one input mode. Press on / press
off modes only light or blank a button; they cannot swap colors.
Bytes 7, 8, 12, 16+ are preserved from the read and never changed.

### Button ids → control names  (GameColors.cs static constructor)

UP 1, DOWN 2, LEFT 3, RIGHT 4, BUTTON1 5, BUTTON2 6, BUTTON3 7, BUTTON7 8,
BUTTON4 9, BUTTON5 10, BUTTON6 11, BUTTON8 12, EB1 13, EB2 14, COIN 15,
START 16, GUIDE 17, JOYSTICK 18, TRACKBALL 19.
Control names are `P<player>_<NAME>`, e.g. `P1_BUTTON3`.

## How RPEGBlinky sets a game's colors  (Lighting.cs `Change`)

1. Open every player interface; read identity and settings.
2. For each slot `0 .. settings[6]-1`: read it, map its button id to a control
   name, look the name up in the game's palette.
3. Missing from palette → black, except JOYSTICK, TRACKBALL, EB1, EB2, GUIDE,
   which keep their board color.
4. Save the original reports to `active-colors.json`, write the changed slots
   with `0xA0|slot`, read each back to verify.
5. On game exit, write the originals back and delete the backup.

## Does a color write wear the board's memory?

**Probably not, but unproven.** `0xA0` writes are never followed by the `0x80`
save in the game-launch path, and the Palette Editor has a distinct "Save to
Board" step that sends `0x80`. That RPEGBlinky has to restore the originals on
exit says the change survives until power-off but is not the saved default.
*Inferred from code structure; confirm at the cabinet by power-cycling after a
color change.* The Linux tool will never send `0x80` outside an explicit
"save as board default" action.

## Panel animation (read in RPEGBlinky 2.88's leftover code and CHANGELOG; not seen on hardware)

Not a board feature. RPEGBlinky 2.29 to 2.31 played a rainbow wave at startup and a rainbow
off-wipe at shutdown by sending ordinary LED writes, 24 frames, each LED given a position from
0 to 1 across the panel. 2.32 removed both; 2.88 keeps only the code that recovers a panel left
dark. `rpegblinky/wave.py` uses the same hue formula. How many frames a second the board takes
is not known; `rpegctl animate` measures it.

Measured on the cabinet (2026-12-13, build 23, writes not read back): about 3.8 ms per LED
write, so 76.5 ms for all 20 lights written one after another, about 13 frames a second.
The board's own idle rainbow (idle effect 5) runs inside its firmware and looks smoother; how
it is computed has not been read. Build 24 writes both players at the same time and puts
lights 7 and 8 (Coin, Start) ahead of light 1 in the wave.

Build 24 on the cabinet (2026-12-13, not read back): writing both players together took
40.0 ms per full-panel rainbow frame, 25 frames a second, and the owner called the rainbow
smooth at 5 and 10 seconds a loop. Dim took 15.0 ms a frame (52 frames a second sent); at 10
seconds a pass it was too slow, each light visibly dimming in turn; about 4 seconds was liked best.

## Not yet read

`RpegColorSessionRuntime.cs` (1,577 lines) is the path newer releases actually
use at game start; it uses the same `0xA0` write (line 1182) but adds session
bookkeeping I have not gone through. Also unread in full: press modes, attract,
XInput direction, input-mode switching, MAME cfg routing.

## Observed on hardware (2026-12-11, Batocera 44Ac2u2, user's cabinet)

Reported by the user from the cabinet, via photos of `rpegctl detect` and a description of `rpegctl test`:

- The Linux hidraw framing works: identity, settings and LED reads all returned sane data.
- The board presents **four** player interfaces (`/dev/hidraw5`, `6`, `8` seen for players 2 to 4),
  each reporting 10 LEDs and input mode 2 (Two-player), even though only players 1 and 2 are wired.
- LED order per player: BUTTON1..6, COIN, START, EB1, EB2. No JOYSTICK LED on this board.
- LED writes (0xA0|slot) take effect, and restoring the originals works.
- Still not observed: whether writes survive a power cycle. (Settings writes were later
  confirmed with the idle hold; the "pressed-color triple" was a misreading, see above.)

### Colors revert on input unless the board is held active (observed 2026-12-11)

After `rpegctl fill red`, touching the joystick or a button put every LED back to the board's
saved colors. LED writes alone are not enough.

RPEGBlinky handles this in `RpegIdleModeRuntime` (read in decompiler): for the whole frontend
session it writes each player's settings with idle mode `[11] = 2` and idle time `[12] = 0`
(command 0x81, `[2]=4`, `[4]=1`, bytes 5..12 copied from the current settings), verifies bytes
5..12 by reading back, and journals the originals to put back at exit. `device.hold()` /
`device.release()` now do the same around `apply()` / `restore()`.

Also read in `RpegPressModeRuntime`: settings `[5]` is the display mode. 2 = always on,
3 = press on, 8 = press off; other values are the board's animated modes.

Not yet observed: that the hold actually stops the revert on this board, and whether a
settings write survives a power cycle.

### Idle hold confirmed on hardware (2026-12-11)

User's board reported display mode 2, idle mode 5, idle time 30 for players 1 and 2. With the
hold in place, `rpegctl fill red` stayed red through joystick and button input; `rpegctl default`
restored the colors and the idle settings, and the board's idle effect ran again after its wait.
So the 0x81 settings write and its read-back work on Linux. Still not observed: power-cycle behaviour.

## Press mode write (build 22)

`protocol.display_write(current, mode)` builds a `0x81` settings write from a fresh settings
read with only `[5]` changed, to 2 (always on), 3 (lights when pressed) or 8 (goes dark when
pressed). Values read in the decompiler (`RpegPressModeRuntime`); the board reported `[5]=2`
on 2026-12-11. **Writing `[5]` has not yet been tried on hardware.** The board's original
value is kept in `press-mode.json` and written back when the board is given its own colors
back, if `[5]` is still what we set. A board reporting any other value is not written.
The save command `0x80` is not sent.
