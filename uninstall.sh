#!/bin/sh
# Removes RPEG Blinky from a Batocera cabinet and hands the lights back to the board.
#     sh uninstall.sh            keeps your colors and settings
#     sh uninstall.sh --purge    removes those too
ROOT="${RPEGBLINKY_ROOT:-/userdata}"
DEST="$ROOT/system/rpegblinky"
ES="$ROOT/system/configs/emulationstation/scripts"

if [ -x "$DEST/rpegctl" ]; then
    RPEGBLINKY_HOME="$DEST" "$DEST/rpegctl" default >/dev/null 2>&1 \
        && echo "Lights handed back to the board's own colors." \
        || echo "Could not reach the board; its own colors return when it is next powered on."
fi

if command -v batocera-services >/dev/null 2>&1; then
    batocera-services disable rpegblinky >/dev/null 2>&1
fi
rm -f "$ROOT/system/services/rpegblinky" "$ROOT/system/scripts/rpegblinky.sh"
for event in game-selected system-selected screensaver-start screensaver-stop quit; do
    rm -f "$ES/$event/rpegblinky.sh"
    rmdir "$ES/$event" 2>/dev/null
done
rm -rf "$ROOT/roms/pygame/rpegblinky"
rm -f "$ROOT/roms/pygame/images/RPEG Blinky-marquee.png"

if [ "$1" = "--purge" ]; then
    rm -rf "$DEST"
    echo "RPEG Blinky removed, including your colors and settings."
else
    rm -rf "$DEST/rpegblinky"
    rm -f "$DEST/rpegctl" "$DEST/uninstall.sh" "$DEST/.installed"
    echo "RPEG Blinky removed. Your colors and settings are still in $DEST"
fi
exit 0
