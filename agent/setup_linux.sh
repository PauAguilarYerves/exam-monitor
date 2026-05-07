#!/bin/bash
# Ejecutar con: sudo bash setup_linux.sh
# Configura monitorización DNS en Linux Mint para todos los navegadores

set -e

# --- Deshabilitar DoH en Chrome ---
mkdir -p /etc/opt/chrome/policies/managed
cat > /etc/opt/chrome/policies/managed/network-policy.json << 'EOF'
{
  "DnsOverHttpsMode": "off",
  "BuiltInDnsClientEnabled": false
}
EOF

# --- Deshabilitar DoH en Chromium ---
mkdir -p /etc/chromium/policies/managed
cp /etc/opt/chrome/policies/managed/network-policy.json /etc/chromium/policies/managed/

# --- Deshabilitar DoH en Firefox ---
FIREFOX_DIR=$(find /usr/lib /usr/lib64 -name "firefox" -type d 2>/dev/null | head -1)
if [ -n "$FIREFOX_DIR" ]; then
    mkdir -p "$FIREFOX_DIR/distribution"
    cat > "$FIREFOX_DIR/distribution/policies.json" << 'EOF'
{
  "policies": {
    "DNSOverHTTPS": { "Enabled": false, "Locked": true }
  }
}
EOF
fi

# --- Instalar y configurar dnsmasq ---
apt-get install -y dnsmasq > /dev/null 2>&1

# Backup config original
cp /etc/dnsmasq.conf /etc/dnsmasq.conf.bak 2>/dev/null || true

cat > /etc/dnsmasq.d/dns-cache.conf << 'EOF'
log-queries
log-facility=/var/log/exam-dns.log
server=8.8.8.8
server=8.8.4.4
EOF

# Crear log con permisos de lectura para todos
touch /var/log/exam-dns.log
chmod 644 /var/log/exam-dns.log

# Mantener permisos tras reinicios de dnsmasq
cat > /etc/logrotate.d/exam-dns << 'LOGROTATE'
/var/log/exam-dns.log {
    daily
    rotate 7
    compress
    missingok
    notifempty
    create 644 root adm
    postrotate
        systemctl kill -s HUP dnsmasq
    endscript
}
LOGROTATE

# Desactivar systemd-resolved para que dnsmasq tome el control del DNS
if systemctl is-active --quiet systemd-resolved; then
    systemctl disable --now systemd-resolved
    rm -f /etc/resolv.conf
    echo "nameserver 127.0.0.1" > /etc/resolv.conf
fi

systemctl enable dnsmasq
systemctl restart dnsmasq

# Instalar dependencias Python del agente
pip3 install requests --break-system-packages -q 2>/dev/null || pip3 install requests -q

echo ""
echo "Listo. DNS redirigido por dnsmasq con logging activado."
echo "Log DNS: /var/log/exam-dns.log"
echo "Cierra y vuelve a abrir los navegadores."
