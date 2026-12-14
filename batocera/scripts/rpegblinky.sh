#!/bin/sh
# Batocera game hook. Install in /userdata/system/scripts/.
# Batocera calls it as:  <gameStart|gameStop> <system> <emulator> <core> <rom path>
# Every call is logged so the real arguments can be checked on the cabinet.

HOME_DIR="${RPEGBLINKY_HOME:-/userdata/system/rpegblinky}"
RPEGCTL="${RPEGCTL:-$HOME_DIR/rpegctl}"
export RPEGBLINKY_HOME="$HOME_DIR"

echo "$(date '+%Y-%m-%d %H:%M:%S')  game-hook: $*" >> "$HOME_DIR/hooks.log" 2>/dev/null

event="$1"
system="$2"
for rom in "$@"; do :; done      # the ROM path is the last argument

case "$event" in
    gameStart) "$RPEGCTL" event game-start "$system" "$rom" ;;
    gameStop)  "$RPEGCTL" event game-stop ;;
esac
exit 0
