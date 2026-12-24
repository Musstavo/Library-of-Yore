#!/usr/bin/env bash
# Adds the built Linux app to the application menu for the current user.
# Usage: bash tools/install_linux.sh [--remove]
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
built_app="$project_dir/dist/LibraryOfYore"

data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
app_file="$HOME/.local/bin/library-of-yore"
icon_file="$data_home/icons/hicolor/512x512/apps/library-of-yore.png"
desktop_file="$data_home/applications/library-of-yore.desktop"

if [ "${1:-}" = "--remove" ]; then
    rm -f "$app_file" "$icon_file" "$desktop_file"
    echo "Removed Library of Yore. Your library was not touched."
    exit 0
fi

if [ ! -f "$built_app" ]; then
    echo "dist/LibraryOfYore doesn't exist yet. Build it first: python build.py" >&2
    exit 1
fi

install -Dm755 "$built_app" "$app_file"
install -Dm644 "$project_dir/assets/logo_icon.png" "$icon_file"

mkdir -p "$(dirname "$desktop_file")"
cat > "$desktop_file" <<EOF
[Desktop Entry]
Type=Application
Name=Library of Yore
Comment=Track your web novel and manga reading progress
Exec="$app_file"
Icon=library-of-yore
Terminal=false
Categories=Office;
StartupWMClass=library-of-yore
EOF

echo "Installed. Look for Library of Yore in your application menu."
