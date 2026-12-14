# RPEGBlinky palettes and game matching (recovered from RPEGBlinky 2.88)

Status: read in decompiled C# (`GameColors.cs`, `Program.cs`), not run.

## Files (all in the RPEGBlinky folder)

- `Colors.ini` — the user's palettes. Created on first run from a copy embedded
  in the app (44,278 lines, audited against MAME 0.289).
- `MameControls.csv.gz` (embedded) — 36,672 rows: `rom,coins,players,p1mask,p2mask,p3mask,p4mask`.
  Each mask's bits 0–7 mean BUTTON1–8 is used by that player.
- `active-colors.json` — backup of the board's original LED reports during a session.
- `selected-game.json` — `[rom, platform]` of the game highlighted in the frontend.
- `*.rpegprofile.json` — exported per-game profiles (format not yet read).

## Colors.ini format

    ; comment            (also #)
    [romname]                     shared arcade section
    P1_BUTTON1=Red
    P1_START=#00FF80
    [Platform Name:romname]       per-platform game override; wins even if empty
    ROM=othername                 redirect to the shared [othername] section
    [fallback:Platform Name]      platform default palette

Values are .NET color names or `#RRGGBB`. `Green` means pure `#00FF00`.
Section and key names are case-insensitive.

## Matching a launched game

Inputs: ROM path and a platform/emulator label.

1. ROM name = file name, lower-cased, with one of these extensions removed:
   `.zip .7z .chd .xml .exe .elf .lst .bin .dat .acgame`.
2. The platform label is normalised. Anything starting with "mame", plus
   `arcade`, `fbneo`, `finalburnneo`, counts as **mame**. A fixed list maps
   emulator names to arcade platforms (Sega Model 1/2/3, Naomi, Atomiswave,
   CPS-1/2/3, Neo Geo MVS, TeknoParrot, …). Everything else is used as typed.
3. Lookup order:
   1. `[Platform:rom]` (following `ROM=` if present)
   2. `[rom]` — arcade platforms only
   3. `[fallback:Platform]` — not for mame
   4. mame only: white for every button, start and coin the game uses, from
      `MameControls.csv.gz`
   5. nothing → leave the board's own colors
4. For arcade games, joysticks of players the game doesn't use are turned off.

## Command line (LEDBlinky-style events, `Program.cs`)

| Argument | Meaning |
|---|---|
| `1` | frontend started |
| `2` | frontend closed — restore board |
| `3` | game start, using the last selected game |
| `4` | game stop |
| `5` / `6` | screensaver start / stop (attract) |
| `8` | list/platform change — clear selection |
| `9 <rom> <platform>` | game highlighted — preview its colors |
| `<rom> <platform>` | game start for that ROM |
| `--apply`, `--preview`, `--restore` | manual use |

These map directly onto Batocera's game-start/stop and EmulationStation's
`game-selected` / `system-selected` / screensaver scripts.

## Licensing note

`Colors.ini` and `MameControls.csv.gz` are RPEG's data. The Linux tool should
read them from the user's own RPEGBlinky download at install time, not ship copies.
