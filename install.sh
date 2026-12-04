#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/.local/share/media-dock"
DESKTOP_DIR="$HOME/.local/share/applications"
# Upgrades should never try to install OS packages silently or prompt for sudo.
SKIP_DEPS=false
if [[ "${1:-}" == "--no-deps" ]]; then SKIP_DEPS=true; fi
# Record the previous installed version before replacing its files.
previous_version=""
if [[ "$SKIP_DEPS" == true && -f "$INSTALL_DIR/version.py" ]]; then
  previous_version="$(sed -n 's/^VERSION = "\([^"]*\)"$/\1/p' "$INSTALL_DIR/version.py")"
fi
if [[ "$SKIP_DEPS" == false ]] && ! /usr/bin/python3 -c 'import gi; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk' >/dev/null 2>&1; then
  echo "GTK4 Python bindings are missing. Installing packages for Zorin/Ubuntu..."
  if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get install -y python3-gi gir1.2-gtk-4.0
  else
    echo "Install your distro's GTK4 + PyGObject packages, then re-run." >&2
    exit 1
  fi
fi
if [[ "$SKIP_DEPS" == false ]] && ! command -v conky >/dev/null 2>&1; then
  echo "Installing Conky for the actual wallpaper-level widget..."
  if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get install -y conky-all
  else
    echo "Install Conky with your package manager to use the wallpaper widget." >&2
  fi
fi
mkdir -p "$INSTALL_DIR/assets" "$DESKTOP_DIR"
install -m 0644 "$SCRIPT_DIR/media_dock.py" "$INSTALL_DIR/media_dock.py"
install -m 0644 "$SCRIPT_DIR/widget.py" "$INSTALL_DIR/widget.py"
install -m 0644 "$SCRIPT_DIR/config.py" "$INSTALL_DIR/config.py"
# Remove the separate module from an older install; these helpers now live in config.py.
rm -f "$INSTALL_DIR/drive_shortcuts.py"
install -m 0644 "$SCRIPT_DIR/updater.py" "$INSTALL_DIR/updater.py"
install -m 0644 "$SCRIPT_DIR/version.py" "$INSTALL_DIR/version.py"
install -m 0644 "$SCRIPT_DIR/stack_health.py" "$INSTALL_DIR/stack_health.py"
install -m 0644 "$SCRIPT_DIR/flow_chart.py" "$INSTALL_DIR/flow_chart.py"
for optional in automation_backend.py automation_center.py; do
  if [[ -f "$SCRIPT_DIR/$optional" ]]; then
    install -m 0644 "$SCRIPT_DIR/$optional" "$INSTALL_DIR/$optional"
  else
    # OTA bundle inlines these modules into approved legacy filenames.
    rm -f "$INSTALL_DIR/$optional"
  fi
done
install -m 0644 "$SCRIPT_DIR/wallpaper_widget.py" "$INSTALL_DIR/wallpaper_widget.py"
sed "s|__INSTALL_DIR__|$INSTALL_DIR|g" "$SCRIPT_DIR/wallpaper.conky.in" > "$INSTALL_DIR/wallpaper.conky"
chmod 0644 "$INSTALL_DIR/wallpaper.conky"
install -m 0644 "$SCRIPT_DIR/assets/media-dock.svg" "$INSTALL_DIR/assets/media-dock.svg"
cat > "$DESKTOP_DIR/media-dock.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Media Dock
Comment=Launcher for your home media apps
Exec=/usr/bin/python3 $INSTALL_DIR/media_dock.py
Icon=$INSTALL_DIR/assets/media-dock.svg
Terminal=false
StartupNotify=true
Categories=AudioVideo;Network;Utility;
Keywords=Plex;Seerr;Sonarr;Radarr;Lidarr;Immich;media;
EOF
cat > "$DESKTOP_DIR/media-dock-widget.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Media Dock Widget
Comment=Compact desktop widget for your media services
Exec=/usr/bin/python3 $INSTALL_DIR/widget.py
Icon=$INSTALL_DIR/assets/media-dock.svg
Terminal=false
StartupNotify=false
Categories=AudioVideo;Network;Utility;
Keywords=Plex;Seerr;media;widget;
EOF
cat > "$DESKTOP_DIR/media-dock-stack-flow.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Media Dock Stack Flow
Comment=See how your media stack and VPN are connected
Exec=/usr/bin/python3 $INSTALL_DIR/flow_chart.py
Icon=$INSTALL_DIR/assets/media-dock.svg
Terminal=false
StartupNotify=true
Categories=AudioVideo;Network;Utility;
Keywords=VPN;Gluetun;flow;network;docker;
EOF
cat > "$DESKTOP_DIR/media-dock-wallpaper.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Media Dock Wallpaper Widget
Comment=Start the Conky wallpaper status monitor
Exec=/usr/bin/python3 $INSTALL_DIR/wallpaper_widget.py --start
Icon=$INSTALL_DIR/assets/media-dock.svg
Terminal=false
StartupNotify=false
Categories=AudioVideo;Network;Utility;
Keywords=VPN;Gluetun;widget;Conky;desktop;
EOF
chmod 0644 "$DESKTOP_DIR/media-dock.desktop" "$DESKTOP_DIR/media-dock-widget.desktop" \
  "$DESKTOP_DIR/media-dock-stack-flow.desktop" "$DESKTOP_DIR/media-dock-wallpaper.desktop"
# Refresh previously-enabled auto-start entries on reinstall.
if [ -f "$HOME/.config/autostart/media-dock-widget.desktop" ]; then
    install -m 0644 "$DESKTOP_DIR/media-dock-widget.desktop" "$HOME/.config/autostart/media-dock-widget.desktop"
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" || true
fi
# A successful upgrade can be acknowledged by the new launcher even when
# the previous launcher did not pass a restart confirmation environment flag.
if [[ -n "$previous_version" ]]; then
  installed_version="$(sed -n 's/^VERSION = "\([^"]*\)"$/\1/p' "$INSTALL_DIR/version.py")"
  if [[ -n "$installed_version" && "$previous_version" != "$installed_version" ]]; then
    (umask 077; printf '%s\n%s\n' "$previous_version" "$installed_version" > "$INSTALL_DIR/.update-complete") || true
  fi
fi
# Refresh a running opt-in bridge after OTA upgrades, without enabling it by default.
if systemctl --user is-active --quiet media-dock-chatgpt-bridge.service 2>/dev/null; then
  systemctl --user restart media-dock-chatgpt-bridge.service || true
fi
if systemctl --user is-active --quiet media-dock-remote.service 2>/dev/null; then
  systemctl --user restart media-dock-remote.service || true
fi
# Start the local recorder by default; respect a previous explicit disable.
if ! /usr/bin/python3 "$INSTALL_DIR/config.py" --flight-install; then
  echo "Flight Recorder could not start; use its Start recording control after login." >&2
fi
printf '\nInstalled Media Dock, Stack Flow and two desktop widget modes.\n'
printf 'Wallpaper: gtk-launch media-dock-wallpaper\n'
printf 'Stack Flow: gtk-launch media-dock-stack-flow\n'
printf 'Existing service settings were preserved.\n'
printf 'To check for updates: /usr/bin/python3 ~/.local/share/media-dock/updater.py --check\n'
printf 'For the wallpaper layer, log in to Zorin on Xorg if necessary.\n\n'
