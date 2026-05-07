#!/bin/bash
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log()  { echo -e "${GREEN}[+]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }
err()  { echo -e "${RED}[x]${NC} $1"; exit 1; }
info() { echo -e "${BLUE}[i]${NC} $1"; }

echo ""
echo -e "${BLUE}╔═══════════════════════════════════╗${NC}"
echo -e "${BLUE}║        ExamMonitor Installer      ║${NC}"
echo -e "${BLUE}╚═══════════════════════════════════╝${NC}"
echo ""

# Detectar modo
MODE=""
if [ "$1" == "--server" ]; then
    MODE="server"
elif [ "$1" == "--agent" ]; then
    MODE="agent"
else
    echo "¿Qué quieres instalar en este equipo?"
    echo ""
    echo "  1) Servidor (PC del profesor — dashboard web)"
    echo "  2) Agente   (PC del alumno — monitorización)"
    echo ""
    read -p "Elige [1/2]: " choice
    case $choice in
        1) MODE="server" ;;
        2) MODE="agent" ;;
        *) err "Opción no válida" ;;
    esac
fi

INSTALL_DIR="/opt/exammonitor"
REPO="https://raw.githubusercontent.com/PauAguilarYerves/ExamMonitor/main"

# Dependencias comunes
log "Comprobando dependencias..."
if ! command -v python3 &>/dev/null; then
    err "Python3 no está instalado. Instálalo con: sudo apt install python3"
fi
if ! command -v pip3 &>/dev/null; then
    warn "pip3 no encontrado, instalando..."
    apt-get install -y python3-pip &>/dev/null || python3 -m ensurepip --upgrade
fi

# ─────────────────────────────────────────
# SERVIDOR
# ─────────────────────────────────────────
if [ "$MODE" == "server" ]; then
    log "Instalando servidor ExamMonitor..."

    mkdir -p "$INSTALL_DIR/server/templates"

    log "Descargando archivos del servidor..."
    curl -fsSL "$REPO/server/server.py" -o "$INSTALL_DIR/server/server.py"
    curl -fsSL "$REPO/server/requirements.txt" -o "$INSTALL_DIR/server/requirements.txt"
    curl -fsSL "$REPO/server/templates/dashboard.html" -o "$INSTALL_DIR/server/templates/dashboard.html"

    log "Instalando dependencias Python..."
    pip3 install flask --break-system-packages -q 2>/dev/null || pip3 install flask -q

    # Crear servicio systemd
    cat > /etc/systemd/system/exammonitor-server.service << EOF
[Unit]
Description=ExamMonitor Server
After=network.target

[Service]
Type=simple
WorkingDirectory=$INSTALL_DIR/server
ExecStart=/usr/bin/python3 $INSTALL_DIR/server/server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    systemctl enable exammonitor-server
    systemctl restart exammonitor-server

    # Obtener IP local
    LOCAL_IP=$(python3 -c "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.connect(('8.8.8.8',80)); print(s.getsockname()[0]); s.close()" 2>/dev/null || echo "localhost")

    echo ""
    log "Servidor instalado y corriendo."
    echo ""
    info "Dashboard disponible en: http://$LOCAL_IP:5000"
    info "IP para configurar los agentes: $LOCAL_IP"
    echo ""
    warn "Apunta esta IP — la necesitarás al instalar los agentes en los PCs de alumnos."
    echo ""
fi

# ─────────────────────────────────────────
# AGENTE
# ─────────────────────────────────────────
if [ "$MODE" == "agent" ]; then
    log "Instalando agente ExamMonitor..."

    # Pedir IP del servidor
    if [ -z "$SERVER_IP" ]; then
        echo ""
        read -p "IP del PC del profesor (servidor): " SERVER_IP
        [ -z "$SERVER_IP" ] && err "La IP del servidor es obligatoria"
    fi

    mkdir -p "$INSTALL_DIR/agent"

    log "Descargando agente..."
    curl -fsSL "$REPO/agent/agent.py" -o "$INSTALL_DIR/agent/agent.py"

    # Configurar IP del servidor
    sed -i "s|http://192.168.6.74:5000|http://$SERVER_IP:5000|g" "$INSTALL_DIR/agent/agent.py"
    log "Servidor configurado: http://$SERVER_IP:5000"

    log "Instalando dependencias Python..."
    pip3 install requests --break-system-packages -q 2>/dev/null || pip3 install requests -q

    log "Configurando DNS con dnsmasq..."
    curl -fsSL "$REPO/agent/setup_linux.sh" | bash

    # Crear servicio systemd
    CURRENT_USER="${SUDO_USER:-$USER}"
    cat > /etc/systemd/system/exammonitor-agent.service << EOF
[Unit]
Description=ExamMonitor Agent
After=network.target

[Service]
Type=simple
User=$CURRENT_USER
ExecStart=/usr/bin/python3 $INSTALL_DIR/agent/agent.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    systemctl enable exammonitor-agent
    systemctl restart exammonitor-agent

    echo ""
    log "Agente instalado y corriendo."
    info "Estado: sudo systemctl status exammonitor-agent"
    info "Logs:   sudo journalctl -u exammonitor-agent -f"
    echo ""
fi
