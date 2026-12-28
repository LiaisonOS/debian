#!/bin/bash
#
# Author  : Sylvain Deguire (VA2OPS)
# Date    : January 2026
# Purpose : Install LiaisonOS persistence system
#
# This should be called from your main install.sh or a live-build hook
#

set -e

SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"


# Create symlink for main command
ln -sf /opt/liaisonos/bin/li-persistence/li-persistence /usr/local/bin/li-persistence

# Install system-level shutdown save service
if [[ -f "${SCRIPT_DIR}/../../../etc/systemd/system/emcomm-persistence-save.service" ]]; then
    cp -v "${SCRIPT_DIR}/../../../etc/systemd/system/emcomm-persistence-save.service" \
          /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable emcomm-persistence-save.service
fi

# Desktop shortcut for manual save
if [[ -f "${SCRIPT_DIR}/../../../usr/share/applications/li-persistence-save.desktop" ]]; then
    cp -v "${SCRIPT_DIR}/../../../usr/share/applications/li-persistence-save.desktop" \
          /usr/share/applications/
fi

# User systemd services are in skel, they'll be copied automatically
# But we need to enable them by default

# Create a firstboot hook to enable user services
cat > /etc/skel/.config/autostart/emcomm-persistence-setup.desktop << 'EOF'
[Desktop Entry]
Type=Application
Name=LiaisonOS Persistence Setup
Exec=/opt/liaisonos/bin/li-persistence/li-persistence-setup-user
Hidden=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
OnlyShowIn=XFCE;
EOF

