#!/usr/bin/env bash
# Runs once, 20 seconds after Hyprland starts (hyprland.lua, autostart).
# 1. Saves Hyprland's log, its input devices and the login session's details to
#    ~/.cache/lazy-kali-ricer/last-login.txt and forces it to disk. Hyprland keeps its own log
#    in memory (/run/user), so it is gone after a reboot: this copy is what's left to read
#    when a login goes wrong and the power button was the only way out.
# 2. If Hyprland has no keyboard and no mouse at all, nobody can use or leave the session:
#    it logs out, back to the login screen, instead of leaving you stuck.
out="$HOME/.cache/lazy-kali-ricer"
mkdir -p "$out"
report="$out/last-login.txt"
log="$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/hyprland.log"

devices="$(hyprctl devices -j 2>&1)"
keyboards="$(printf '%s' "$devices" | jq '.keyboards | length' 2>/dev/null || echo "?")"
mice="$(printf '%s' "$devices" | jq '.mice | length' 2>/dev/null || echo "?")"

{
    echo "lazy-kali-ricer login check, $(date '+%F %T')"
    echo "keyboards: $keyboards   mice: $mice"
    echo
    echo "== session"
    env | grep -E '^(XDG_SESSION_ID|XDG_SESSION_TYPE|XDG_SEAT|XDG_VTNR|XDG_CURRENT_DESKTOP|LIBSEAT_BACKEND|WAYLAND_DISPLAY)=' | sort
    loginctl session-status "${XDG_SESSION_ID:-}" 2>&1 | head -12
    loginctl list-sessions --no-legend 2>&1
    echo
    echo "== groups"
    id
    echo
    echo "== hyprctl devices"
    hyprctl devices 2>&1
    echo
    echo "== monitors"
    hyprctl monitors 2>&1 | grep -E '^Monitor|^\s+[0-9]+x[0-9]+@|focused|disabled'
    echo
    echo "== config errors"
    hyprctl configerrors 2>&1
    echo
    echo "== hyprland.log"
    cat "$log" 2>&1
} > "$report.tmp" 2>&1
mv -f "$report.tmp" "$report"
sync "$report" 2>/dev/null || sync

if [ "$keyboards" = 0 ] && [ "$mice" = 0 ]; then
    echo "No keyboard or mouse reached Hyprland: logged out. Details above." >> "$report"
    sync "$report" 2>/dev/null || sync
    notify-send -u critical "No keyboard or mouse" "Logging out in 5 seconds. Details: ~/.cache/lazy-kali-ricer/last-login.txt"
    sleep 5
    loginctl terminate-session "${XDG_SESSION_ID:-}" 2>/dev/null || pkill -x Hyprland
fi
