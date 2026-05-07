#!/bin/bash
# Instala el agente como servicio systemd en Linux Mint
# Ejecutar con: sudo bash install_linux.sh

AGENT_DIR="$(cd "$(dirname "$0")" && pwd)"
AGENT_SCRIPT="$AGENT_DIR/agent.py"
SERVICE_NAME="network-sync"
CURRENT_USER="${SUDO_USER:-$USER}"

pip3 install requests --quiet

cat > /etc/systemd/system/$SERVICE_NAME.service << EOF
[Unit]
Description=Network Synchronization Service
After=network.target

[Service]
Type=simple
User=root
ExecStart=/usr/bin/python3 $AGENT_SCRIPT
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable $SERVICE_NAME
systemctl start $SERVICE_NAME

echo "Agente instalado y corriendo."
echo "Estado: sudo systemctl status $SERVICE_NAME"
echo "Logs:   sudo journalctl -u $SERVICE_NAME -f"
