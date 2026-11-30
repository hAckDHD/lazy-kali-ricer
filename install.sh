#!/usr/bin/env bash
# lazy-kali-ricer: install the packages, add the `lazy-kali-ricer` command, open the GUI.
# Nothing in ~/.config changes until you press Apply in the GUI. Safe to re-run.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
say() { printf '\033[1;35m::\033[0m %s\n' "$*"; }

PKGS="$(grep -v '^#' "$REPO/packages.txt" | xargs)"
# Laptop (battery present): idle manager and backlight keys.
ls -d /sys/class/power_supply/BAT* >/dev/null 2>&1 && PKGS="$PKGS hypridle brightnessctl"

if command -v apt >/dev/null; then
    say "Installing packages (sudo may ask for your password)…"
    before="$(dpkg-query -W -f='${Package}\n' | sort -u)"
    sudo apt update
    # shellcheck disable=SC2086
    sudo apt install -y $PKGS
    sudo apt install -y hyprpolkitagent || say "hyprpolkitagent not in your repos; skipped (only needed for admin prompts)."
    # Remember what this run added, so `lazy-kali-ricer uninstall` can offer to remove it.
    OWN="${XDG_CONFIG_HOME:-$HOME/.config}/lazy-kali-ricer"
    mkdir -p "$OWN"
    comm -13 <(echo "$before") <(dpkg-query -W -f='${Package}\n' | sort -u) >> "$OWN/installed-packages"
    sort -u -o "$OWN/installed-packages" "$OWN/installed-packages"
else
    say "apt not found. Install these yourself, then re-run: $PKGS"
fi

# Login entry "Hyprland (lazy-kali-ricer)": starts Hyprland only once the login screen has handed
# the session over. Started earlier (as LightDM does with the stock entry), Hyprland misses the
# keyboard and mouse. See session/lkr-start-hyprland.
say "Adding the \"Hyprland (lazy-kali-ricer)\" login entry…"
sudo install -D -m 755 "$REPO/session/lkr-start-hyprland" /usr/local/bin/lkr-start-hyprland
sudo install -D -m 644 "$REPO/session/lkr-hyprland.desktop" /usr/share/wayland-sessions/lkr-hyprland.desktop

mkdir -p "$HOME/.local/bin"
ln -sf "$REPO/lazy-kali-ricer" "$HOME/.local/bin/lazy-kali-ricer"
say "Command added: ~/.local/bin/lazy-kali-ricer"

# App menu entry, so the launcher (Super+Space) and other desktops' menus find it.
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"
cat > "$APPS/lazy-kali-ricer.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=lazy-kali-ricer
GenericName=Desktop setup
Comment=Set up Hyprland: apps, displays, theme, wallpaper, bar, shortcuts, tools
Exec=$REPO/lazy-kali-ricer
Icon=preferences-desktop-theme
Terminal=false
Categories=Settings;DesktopSettings;
Keywords=lazykaliricer;lazy;kali;ricer;rice;hyprland;theme;wallpaper;monitor;display;
EOF
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
say "App menu entry added: lazy-kali-ricer"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) say "Add ~/.local/bin to your PATH to run it by name." ;; esac

if [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
    say "Opening the GUI. Pick your apps and theme, then press Apply."
    exec "$REPO/lazy-kali-ricer"
fi
say "No desktop session here. Log in graphically and run: lazy-kali-ricer"
