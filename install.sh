#!/bin/sh
# Installs RPEG Blinky on a Batocera cabinet. Run it from the folder you copied over:
#     sh install.sh
# Safe to run again after an update: your colors and settings are kept.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
ROOT="${RPEGBLINKY_ROOT:-/userdata}"
DEST="$ROOT/system/rpegblinky"
ES="$ROOT/system/configs/emulationstation/scripts"

if [ ! -d "$ROOT" ]; then
    echo "Cannot find $ROOT. This installer is meant to run on the Batocera cabinet." >&2
    exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 was not found, so RPEG Blinky cannot run here." >&2
    exit 1
fi

echo "Installing RPEG Blinky into $DEST"
mkdir -p "$DEST"
rm -rf "$DEST/rpegblinky"
mkdir -p "$DEST/rpegblinky"
cp "$SRC"/rpegblinky/*.py "$DEST/rpegblinky/"
mkdir -p "$DEST/rpegblinky/assets"
cp "$SRC"/rpegblinky/assets/* "$DEST/rpegblinky/assets/"
cp "$SRC/rpegctl" "$SRC/uninstall.sh" "$DEST/"
chmod +x "$DEST/rpegctl"
: > "$DEST/.installed"

# RPEG's stock game palette, if this bundle carries it. Never replaces colors already here.
for name in Colors.ini MameControls.csv.gz; do
    if [ -f "$SRC/data/$name" ] && [ ! -f "$DEST/$name" ]; then
        cp "$SRC/data/$name" "$DEST/$name"
        echo "Added the stock $name."
    fi
done

mkdir -p "$ROOT/system/scripts"
cp "$SRC/batocera/scripts/rpegblinky.sh" "$ROOT/system/scripts/rpegblinky.sh"
chmod +x "$ROOT/system/scripts/rpegblinky.sh"

for event in game-selected system-selected screensaver-start screensaver-stop quit; do
    mkdir -p "$ES/$event"
    cp "$SRC/batocera/es-hook.sh" "$ES/$event/rpegblinky.sh"
    chmod +x "$ES/$event/rpegblinky.sh"
done

mkdir -p "$ROOT/roms/pygame/rpegblinky"
cp "$SRC/batocera/pygame/rpegblinky/RPEG Blinky.pygame" "$ROOT/roms/pygame/rpegblinky/"

# The marquee picture for the "RPEG Blinky" entry. Other games in the list are left alone,
# and so is a marquee you chose yourself.
mkdir -p "$ROOT/roms/pygame/images"
cp "$SRC/batocera/pygame/images/RPEG Blinky-marquee.png" "$ROOT/roms/pygame/images/"
(cd "$DEST" && python3 -m rpegblinky.artwork "$ROOT/roms/pygame/gamelist.xml") \
    || echo "Could not add the marquee picture to the Pygame game list. Everything else is installed."

mkdir -p "$ROOT/system/services"
cp "$SRC/batocera/services/rpegblinky" "$ROOT/system/services/rpegblinky"
chmod +x "$ROOT/system/services/rpegblinky"
if command -v batocera-services >/dev/null 2>&1; then
    batocera-services enable rpegblinky >/dev/null 2>&1 \
        && echo "Start-at-boot service enabled." \
        || echo "Could not enable the start-at-boot service. Turn on 'rpegblinky' under System Settings > Services."
else
    echo "Turn on 'rpegblinky' under System Settings > Services so it starts at boot."
fi

# Earlier copies dropped on the share: folders and zips named rpeg-blinky*, and the
# __MACOSX leftovers a Mac adds when it zips them. The copy being installed is kept.
for old in "$ROOT"/rpeg-blinky* "$ROOT"/__MACOSX/rpeg-blinky*; do
    [ -e "$old" ] || continue
    full="$(cd "$(dirname "$old")" && pwd)/$(basename "$old")"
    case "$SRC/" in "$full"/*) continue ;; esac
    rm -rf "$old" && echo "Removed old copy: $old"
done
rmdir "$ROOT/__MACOSX" 2>/dev/null || true

cat <<TEXT

Installed. Next:
  1. Check the board is seen:        $DEST/rpegctl detect
  2. Walk each light in turn:        $DEST/rpegctl test
  3. If only two players are wired:  $DEST/rpegctl players 2
  4. In Batocera: Game Settings > Update Gamelists, then open "RPEG Blinky" under Pygame.
To remove it later:                  sh $DEST/uninstall.sh
TEXT
