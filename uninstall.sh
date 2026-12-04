#!/usr/bin/env bash
set -euo pipefail
/usr/bin/python3 "$HOME/.local/share/media-dock/wallpaper_widget.py" --stop 2>/dev/null || true
systemctl --user disable --now media-dock-chatgpt-bridge.service 2>/dev/null || true
rm -f -- "$HOME/.config/systemd/user/media-dock-chatgpt-bridge.service"
systemctl --user disable --now media-dock-remote.service 2>/dev/null || true
rm -f -- "$HOME/.config/systemd/user/media-dock-remote.service"
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user disable --now media-dock-flight-recorder.service 2>/dev/null || true
rm -f -- "$HOME/.config/systemd/user/media-dock-flight-recorder.service"
systemctl --user daemon-reload 2>/dev/null || true
# Keep the private Flight Recorder history for a later reinstall.
rm -rf -- "$HOME/.local/share/media-dock"
rm -f -- "$HOME/.local/share/applications/media-dock.desktop"
rm -f -- "$HOME/.local/share/applications/media-dock-widget.desktop"
rm -f -- "$HOME/.config/autostart/media-dock-widget.desktop"
rm -f -- "$HOME/.config/autostart/media-dock-wallpaper.desktop"
rm -f -- "$HOME/.local/share/applications/media-dock-stack-flow.desktop"
rm -f -- "$HOME/.local/share/applications/media-dock-wallpaper.desktop"
echo "Media Dock and its widget removed. Settings preserved in ~/.config/media-dock/config.json"
