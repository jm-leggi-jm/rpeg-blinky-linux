# RPEG Blinky for Batocera

Per-game button lighting for the RPEG x Brook arcade encoder on a
[Batocera](https://batocera.org) cabinet. It is a Linux counterpart to RPEGBlinky, the
Windows program RPEG Electronics makes for the same board.

## What it is for

RPEGBlinky lights each game's buttons in that game's colors, but it runs on Windows as a
LaunchBox plugin. On Batocera the board could only show the colors saved in its own memory.
This project brings the per-game lighting to Batocera:

- button colors change when a game starts and go back when it ends;
- the lights follow the menu while you browse systems and collections;
- colors are edited on the cabinet itself, full screen, with the joystick and buttons;
- a dim sweep at game start, screensaver lights, brightness and "when pressed" settings.

## Credit

RPEGBlinky and the RPEG x Brook encoder are the work of
[RPEG Electronics](https://rpegelectronics.com). This project exists because of theirs and
is published with the creator's permission. It is a separate, unofficial program: please
do not ask RPEG for support with it.

From RPEGBlinky 2.88 this project uses:

- the board's lighting commands and the `Colors.ini` format, worked out by reading the
  Windows program (see [docs/protocol.md](docs/protocol.md) and
  [docs/palettes.md](docs/palettes.md));
- `data/Colors.ini`, RPEG's stock game colors, and `data/MameControls.csv.gz`, their table
  of the buttons each arcade game uses, both included unchanged;
- the RPEG logo and RPEGBlinky icon in the marquee picture.

Everything else (the Python program, the editor, the Batocera hooks and the tests) was
written for this project.

## Status

Running on one cabinet: Batocera 44, encoder in XInput mode, two players with eight lit
buttons each. Other panel layouts, players 3 and 4 and other Batocera versions are
untested. The automated tests use a simulated board.

It never sends the board's "save to memory" command, so the colors you saved on the
board from Windows stay as they are and come back at power-on.

## Install

1. Copy this whole folder to the cabinet, for example over the network share to
   `share/system/rpeg-blinky-install` (that is `/userdata/system/rpeg-blinky-install`).
2. Connect over SSH and run:

       sh /userdata/system/rpeg-blinky-install/install.sh

3. If only players 1 and 2 are wired: `/userdata/system/rpegblinky/rpegctl players 2`
4. In Batocera: Game Settings > Update Gamelists. "RPEG Blinky" appears under Pygame.

The bundle carries RPEG's stock game palette (taken from RPEGBlinky 2.88) and installs it
if the cabinet has none. Running `install.sh` again keeps your colors and settings.

Optional: to bring over colors you edited in the Windows Palette Editor, copy that
folder's `Colors.ini` and `MenuPalette.json` to the cabinet and run
`rpegctl import <folder> --replace`.

## What gets installed

| Where | What |
| --- | --- |
| `/userdata/system/rpegblinky/` | the program, your `Colors.ini`, menu colors, logs |
| `/userdata/system/scripts/rpegblinky.sh` | runs when a game starts and stops |
| `/userdata/system/configs/emulationstation/scripts/*/rpegblinky.sh` | menu browsing, screensaver, quit |
| `/userdata/system/services/rpegblinky` | resets the lights at boot |
| `/userdata/roms/pygame/rpegblinky/` | the on-cabinet editor |
| `/userdata/roms/pygame/images/RPEG Blinky-marquee.png` | the marquee picture for the editor's entry |
| `/userdata/roms/pygame/gamelist.xml` | one entry added for "RPEG Blinky", pointing at that picture |

The marquee picture (1920x360) is made from the artwork in RPEG's own Windows program. The
installer only adds to the Pygame game list: other games are untouched, a marquee you picked
yourself is kept, and the first time it changes the list it saves the old one beside it as
`gamelist.xml.before-rpegblinky`. Run Game Settings > Update Gamelists (or restart) to see it.

## The editor

Open "RPEG Blinky" from the Pygame system.

The first screen lists the same collections as Batocera's carousel. It reads Batocera's own
files each time it opens, so new systems, groups and collections show up by themselves.

- **Menu and default colors** is at the top, then **Recently played** (your last 10 games).
- A system with its own default (SNES, Neo-Geo, ...) opens that default on the panel. Its
  "more" button has **Edit a game...** for one game's colors.
- A group (Arcade, Mega Drive, ...) lists its systems first.
- MAME and FinalBurn Neo are lit game by game, so they open straight to their game list.
- Custom collections list their games. Collections not on the carousel, and hidden systems,
  are under **More collections** and **Hidden systems** at the bottom.
- In a game list, L1 and R1 jump to the previous and next letter. Games marked "own colors"
  have colors saved for them.
- The panel on the right shows the highlighted item's colors before you open it.
- On the panel: move the ring to a button, press Select and pick a color with the stick. The
  real button changes as you move, and the color's name shows at the bottom left. Save writes
  the colors. Back asks before throwing changes away.
- The ring goes to the nearest button in the direction you push, so Start and Coin can be
  reached from any side.
- "More" offers Restore default, Copy player 1 to player 2 and **Fill all with one color**.
- **Palettes** are favorite color layouts. "More" > **Save as a palette** asks for a name
  and keeps the colors now on the panel. On the keyboard: the stick picks a key and South
  types it. **Delete** rubs out the one character before the text cursor and **Clear** empties
  the name. L1 moves the text cursor right and R1 moves it left; or push up from the top row
  to go into the name box and move the cursor with the stick (down or South comes back).
  Start or **Done** saves. East leaves without saving.
  **Load a palette** puts one back on the panel; press Save to keep it for that game or
  system. **Delete a palette** lists them, lights each one as you move, and asks before
  deleting the one you choose ("More" inside the Load list does the same). They are stored in
  `/userdata/system/rpegblinky/SavedPalettes.json` and survive updates.

Any other controller Batocera knows (a Bluetooth pad, for example) also works, using
Batocera's own layout: its OK button selects, its Back button goes back, the button Batocera
calls X is "more", Y jumps to the next letter and Start saves. Hotkey and Select do nothing here.
The hints on screen always name the panel's buttons.

The stick directions and L1/R1 come from Batocera's controller settings. If a controller
isn't set up there, `editor-input.json` (below) is used.

### Music

Batocera stops its menu music whenever it opens a game or a port, so the editor plays the
menu tracks itself: your own in `/userdata/music` if there are any, otherwise Batocera's
stock tracks. It follows Batocera's menu-music switch and volume (Sound Settings).

To silence it or point it at another folder, set `RPEGBLINKY_MUSIC=off` or
`RPEGBLINKY_MUSIC=/some/folder`. What it found is written to
`/userdata/system/rpegblinky/rpegblinky.log` each time the editor opens.

## Brightness

**Brightness** on the editor's home screen steps every button color through 100%, 75%, 50%,
25% and 10%. The buttons change as you step, and the choice is kept across restarts. It
applies to every color RPEG Blinky sends: menus, games and the editor.

It works by sending the board darker colors. It does not touch the board's own brightness
setting, and it does not dim the board's own animations (screensaver lights) or the board's
own saved colors. From a terminal, `rpegctl brightness 40` sets any level from 5 to 100 and
`rpegctl brightness` shows the level along with each board's own brightness value.

The board's own value is a single number whose range has not been measured.
`rpegctl brightness board N` tries one (0 to 255) as a live setting and prints the old value
and the command that puts it back. It is never saved to the board's memory; unplugging the
board also restores it.

### Per palette and per button

While editing a set of colors, **L1** and **R1** step the whole palette brighter and dimmer,
and while choosing a button's color, **stick up/down** steps just that button. Both use the
same steps (100, 75, 50, 25, 10), show on the buttons as you step, and are saved with the
colors: with a game, a system, the menu colors or a named palette. The two readouts at the
bottom right of the editor show the current values.

The three levels multiply: home-screen Brightness x palette x button. A palette at 50% on a
cabinet set to 50% shows at 25%. A lit button is never dimmed all the way to off.

## When pressed

**When pressed** on the editor's home screen chooses what a button's light does while it is
held down. The board does this itself, so it adds no work for the cabinet:

- **Always on** - the light stays as it is (what the board did before).
- **Lights when pressed** - buttons are dark until pressed.
- **Goes dark when pressed** - buttons are lit and go dark while held.

From a terminal: `rpegctl press` shows the choice and each board's display mode;
`rpegctl press always`, `rpegctl press lit` and `rpegctl press dark` set it.

This is a live setting and is never saved to the board's memory. RPEG Blinky remembers the
board's own mode and puts it back when it gives the board its own colors back; unplugging the
board also restores it. The three modes were read from the Windows program and have not yet
been seen working on this cabinet. A board that reports a mode other than these three is left
alone.

## Dim animation

A dark spot sweeps once across the buttons, Coin and Start first, over whatever colors are
showing, each time a game is launched. The game does not wait for it. **Dim animation** on the
editor's home screen chooses how the two players move:

- **One after the other** - across player 1, then across player 2 (the default). About four
  seconds.
- **In sync** - both players at the same time, in step. About two and a half seconds.
- **Crossing** - both at the same time, with player 2 backwards: from its last button up to
  Start and Coin, so the two dark spots cross in the middle.
- **Off** - never.

It no longer plays while browsing the menu. A cabinet that an older build had set to "Menu
browsing" plays One after the other at game start.

Anything newer (another highlight, a launch, the editor) stops it at once, and the buttons
always end on their normal colors. It is sent light by light from the cabinet and nothing is
saved to the board. It does not change the screensaver lights.

## Screensaver lights

While Batocera's screensaver runs, the buttons play one of the board's own animations. Open
**Screensaver lights** on the editor's home screen to choose:

- **Effect:** Rainbow (the default), Breathing, Pastel or Off.
- **Wait:** 15, 30, 45 or 60 seconds after the screensaver starts. 15 is the board's shortest.

The choice is sent to the board each time the screensaver starts and is never saved to the
board's memory. When the screensaver ends, the menu colors come back. How long the cabinet
sits idle before the screensaver starts is a Batocera setting.

## Which colors a game gets

The first of these that exists wins:

1. **The game's own colors.** These are saved in the editor, or come from RPEG's stock list.
2. **MAME and FinalBurn Neo games**: the colors of the original cabinet. If those aren't
   known, the buttons the game uses light white. This works as it always has.
3. **The system's platform default.** Set it by opening the system in the editor.
4. **Built-in colors for the system**, copied from its original controller:
   - SNES: purple face buttons, white L and R.
   - NES: red B and A.
   - Game Boy: magenta.
   - PlayStation: ✕ blue, ○ red, □ pink, △ green.
   - Neo Geo and Neo Geo CD: A red, B yellow, C green, D blue.
   - Xbox, Dreamcast and N64 also have built-in colors.
   - Buttons a system doesn't have stay dark. "Restore default" in a Platform default goes
     back to these.
5. **The CastleCade default.** This is the "Menu and default colors" row: purple buttons with
   blue Start and Coin. The menus use it, and so does anything without colors of its own
   (Ports, Pygame and similar). Change it any time. "Restore default" brings back the purple.

Which physical button is Select, Back, Save and so on is set in
`/userdata/system/rpegblinky/editor-input.json` (created on first run). The numbers are
the joystick's button numbers counted from 0. If the on-screen hints don't match your
panel, change the numbers there. A USB or Bluetooth keyboard always works: arrows, Enter,
Esc, S (save), M (more), [ and ] (previous and next letter). While naming a palette the
keyboard types the name: Enter keeps it, Esc cancels, Backspace rubs out one character.

The screen names the buttons the way Batocera does: panel buttons 1 to 6 are West, North,
L1, South, East and R1. South chooses, East goes back, North opens "More", Start saves.

On some setups Batocera also sends each controller button to the editor as a keyboard
letter. While a palette is being named, a letter that arrives together with a controller
button is ignored, and noted in `/userdata/system/rpegblinky/rpegblinky.log`.

## Command line

    rpegctl detect                    what the board reports
    rpegctl players 2                 use only players 1 and 2 (the board always presents four)
    rpegctl panel south=5 east=6 ...  which light is under each pad button
    rpegctl test                      light each LED in turn
    rpegctl animate                   play a test rainbow wave, time it, put the colors back
    rpegctl animate dim               a dark spot crossing the colors now showing
    rpegctl animate dim --pattern cross     the same with another movement: across, sync or cross
    rpegctl animate rainbow --seconds 5 --loops 3     play it three times, 15 seconds in all
                                      (--frames N fixes the frames per loop; --one-at-a-time
                                      writes player 1 then player 2 instead of both together)
    rpegctl set P1_BUTTON1 red        one button
    rpegctl fill "#00FF00"            every button
    rpegctl brightness 50             dim every color to 50% (5 to 100)
    rpegctl press lit                 buttons light when pressed (always, lit or dark)
    rpegctl default                   back to the board's own colors
    rpegctl show mame sf2.zip         which colors a game would get, and why
    rpegctl apply mame sf2.zip        put them on the board
    rpegctl import <folder>           bring colors over from Windows

## Matching the lights to the buttons Batocera uses

`Colors.ini` speaks in game buttons: `P1_BUTTON1` is the game's first button. Batocera puts
that on a pad button (South for most games, West for Street Fighter and Neo Geo games, and
so on), so the light to use depends on your panel. Tell it once which light is under each
pad button, using the button numbers `rpegctl test` walks through:

    rpegctl panel south=5 east=6 west=1 north=2 l1=3 r1=4
    rpegctl panel            show it
    rpegctl panel clear      forget it (game button 1 lights button 1 again)

The per-game layouts are Batocera's own MAME rules (with its "auto" layout setting). Other
arcade systems such as FinalBurn Neo get the Street Fighter layout for Capcom six-button
fighters and the standard layout for everything else. Console systems are not moved.

## How a game's colors are chosen

1. The game's own section in `Colors.ini` (what the editor saves).
2. For arcade systems, RPEG's shared palette for that ROM name.
3. The platform default, if you set one.
4. For MAME, white on the buttons the game uses.
5. Otherwise the board's own saved colors.

## Not done yet

- **Attract effect tied to the screensaver.** The board's own idle timer still runs
  its saved effect; it is not started and stopped with Batocera's screensaver.
- Pressed-button color effects, MAME control remapping, and custom button order from
  the Windows tool.

## Remove

    sh /userdata/system/rpegblinky/uninstall.sh            keeps your colors
    sh /userdata/system/rpegblinky/uninstall.sh --purge    removes them too

## Development

Python 3 standard library only (Pygame for the editor, which Batocera ships).

    python3 -m unittest discover -s tests

`RPEGBLINKY_FAKE=<file>` makes every command use a simulated two-player board.
`RPEGBLINKY_WINDOW=1280x720` opens the editor in a window. The recovered protocol and
palette format are in [docs/protocol.md](docs/protocol.md) and [docs/palettes.md](docs/palettes.md).

## Licence

The code written for this project is under the MIT licence; see
[LICENSE](LICENSE). As [NOTICE](NOTICE) sets out, RPEG's files and artwork included here
(`data/Colors.ini`, `data/MameControls.csv.gz`, the RPEG logo and the
RPEGBlinky icon) remain RPEG Electronics' and are not covered by it.
