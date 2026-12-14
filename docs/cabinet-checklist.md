# First test on the cabinet

Do these in order and stop at the first one that fails. Each step says what to send back.
`rpegctl` below means `/userdata/system/rpegblinky/rpegctl`, run over SSH.

## 1. Is the board seen?

    rpegctl detect

Expect four players (the board always presents four), each with "input: Two-player" and a list of LEDs.
If only two are wired, run `rpegctl players 2` so the others are left alone.

If it fails: send the full output, plus the output of `lsusb` and `ls -l /dev/hidraw*`.
Nothing has been written to the board at this point.

## 2. Do the lights respond?

    rpegctl test

Expect each LED to light in turn, in the order `detect` listed them, then everything to
return to how it was.

If a light is the wrong one or the wrong color, note which. If nothing lights, send the output.

## 3. Are changes temporary? (do this once)

    rpegctl fill red

Then power the cabinet fully off and on. Expect your saved board colors, not red.
If it comes back red, stop and tell me: per-game switching would be wearing the board's memory.

## 4. Palette

    rpegctl show mame sf2.zip

Expect a list of colors and "Colors.ini for sf2".

## 5. A game

Launch three games from different systems. Expect the colors to change at launch and
return when you exit. Then send:

    tail -20 /userdata/system/rpegblinky/hooks.log

That log records exactly what Batocera passed in, which I could not check without a cabinet.

## 6. The menu

Scroll through an arcade game list. Expect the buttons to follow the highlighted game
shortly after you stop moving. Fast scrolling should not lag behind.

## 7. Screensaver

Let the screensaver start. Expect the board's own saved colors (and its saved idle
effect after the board's own delay). Touch a control: the menu colors return.

## 8. The editor

Update gamelists, open "RPEG Blinky" under Pygame. Check the stick moves the list and
note which physical buttons act as Select, Back, Save and More. Change one button's
color, save, exit, launch that game.

## 9. Brightness

First, what the board itself reports:

    rpegctl brightness

Note the "board brightness value" for each player. Then, in the editor, highlight
**Brightness** on the home screen and press Select a few times. Expect the buttons to dim
at once at each step (100, 75, 50, 25, 10, back to 100). Things to watch for: any delay
or flicker when stepping, colors that shift hue at 25% or 10%, and whether game launches
and menu scrolling feel as quick as before with brightness below 100%.

Optional, to learn the board's own range (not saved; unplugging the board undoes it):

    rpegctl brightness board 1

The command prints the old value and the line that puts it back.

## 10. Palette and button brightness

In the editor open **Menu and default colors**. Press L1 / R1: expect every button to step
dimmer or brighter together and the "Whole palette" readout to follow. Press Select on a
button, then stick down a few times: expect only that button to dim and "This button" to
follow. Save, leave the editor and check the menu shows the same levels.

## 11. When pressed (first time on real hardware)

    rpegctl press

Note each player's "board display mode" (2 was read on 2026-12-11). Then:

    rpegctl press lit

Expect buttons dark until pressed. Then `rpegctl press dark`: expect lit buttons that go dark
while held. Then `rpegctl press always` to go back. Things to report: whether each mode does
what its name says, whether Coin and Start follow it too, and any "press mode could not be
changed" note. If the lights are ever left in a state you do not want, `rpegctl press always`
or unplugging the board undoes it; nothing is saved to the board.

## If anything misbehaves

Send both logs:

    tail -50 /userdata/system/rpegblinky/rpegblinky.log
    tail -50 /userdata/system/rpegblinky/hooks.log

To switch it all off quickly: `sh /userdata/system/rpegblinky/uninstall.sh`
