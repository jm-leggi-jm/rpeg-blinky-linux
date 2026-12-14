#!/bin/sh
# EmulationStation hook. Install one copy in each of
#   /userdata/system/configs/emulationstation/scripts/<event>/
# for: game-selected, system-selected, screensaver-start, screensaver-stop, quit.
# The event is taken from the name of the folder the script sits in.
# It hands off to the background so the menu never waits on the LEDs.

HOME_DIR="${RPEGBLINKY_HOME:-/userdata/system/rpegblinky}"
RPEGCTL="${RPEGCTL:-$HOME_DIR/rpegctl}"
export RPEGBLINKY_HOME="$HOME_DIR"

event="$(basename "$(dirname "$0")")"
echo "$(date '+%Y-%m-%d %H:%M:%S')  es-hook: $event $*" >> "$HOME_DIR/hooks.log" 2>/dev/null

case "$event" in
    game-selected)     "$RPEGCTL" event game-selected "$1" "$2" >/dev/null 2>&1 & ;;
    system-selected)   "$RPEGCTL" event system-selected "$1" >/dev/null 2>&1 & ;;
    screensaver-start) "$RPEGCTL" event screensaver-start >/dev/null 2>&1 & ;;
    screensaver-stop)  "$RPEGCTL" event screensaver-stop >/dev/null 2>&1 & ;;
    quit)              "$RPEGCTL" event frontend-stop >/dev/null 2>&1 & ;;
esac
exit 0
