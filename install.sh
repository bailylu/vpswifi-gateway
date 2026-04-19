#!/bin/bash

set -e

BARK_SERVER="${1:-https://api.day.app}"
BARK_KEY="${2:-}"
WIFI_SSID="${3:-}"
WIFI_PASS="${4:-}"
PLACEHOLDER_BARK_KEY="YOUR_BARK_KEY_HERE"
AP_NAME="vpswifi"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

info()  { echo -e "${GREEN}[+]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[x]${NC} $*"; exit 1; }

[ "$(id -u)" = "0" ] || error "Please run as root: sudo bash install.sh"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_BIN="$(command -v python3 2>/dev/null || command -v python3.9 2>/dev/null || true)"

echo ""
echo "================================================"
echo "   vpswifi gateway installer"
echo "================================================"
echo ""

info "Checking dependencies..."
MISSING=""
for cmd in nmcli curl qrencode; do
    command -v "$cmd" >/dev/null 2>&1 || MISSING="$MISSING $cmd"
done
if [ -z "$PYTHON_BIN" ]; then
    MISSING="$MISSING python3"
fi
if [ -n "$MISSING" ]; then
    warn "Installing missing packages:$MISSING"
    apt-get update -qq
    apt-get install -y -qq python3 curl network-manager qrencode
fi

PYTHON_BIN="$(command -v python3 2>/dev/null || command -v python3.9 2>/dev/null || true)"
[ -n "$PYTHON_BIN" ] || error "Unable to find python3 or python3.9"
info "Using Python: ${PYTHON_BIN}"

if systemctl list-unit-files dnsmasq.service >/dev/null 2>&1; then
    info "Disabling system dnsmasq to avoid hotspot DHCP conflicts..."
    systemctl stop dnsmasq.service 2>/dev/null || true
    systemctl disable dnsmasq.service 2>/dev/null || true
fi

info "Copying files..."
mkdir -p /opt/captive-portal /opt/admin
mkdir -p /etc/NetworkManager/dispatcher.d
mkdir -p /etc/NetworkManager/dnsmasq-shared.d
mkdir -p /var/lib/captive-portal

cp "$SCRIPT_DIR/opt/captive-portal/"*.sh /opt/captive-portal/
cp "$SCRIPT_DIR/opt/captive-portal/"*.py /opt/captive-portal/
cp "$SCRIPT_DIR/opt/admin/admin.py" /opt/admin/
cp "$SCRIPT_DIR/etc/NetworkManager/dispatcher.d/99-portal" /etc/NetworkManager/dispatcher.d/99-portal
cp "$SCRIPT_DIR/etc/NetworkManager/dnsmasq-shared.d/captive.conf" /etc/NetworkManager/dnsmasq-shared.d/captive.conf
cp "$SCRIPT_DIR/etc/systemd/system/"*.service /etc/systemd/system/

chmod +x /opt/captive-portal/*.sh
chmod +x /etc/NetworkManager/dispatcher.d/99-portal

rm -f /root/sms_forwarder.sh
rm -f /var/log/sms-forward.log
info "Files copied"

info "Writing Bark configuration..."
CURRENT_BARK_KEY=""
if [ -r /etc/bark.conf ]; then
    CURRENT_BARK_KEY="$(sed -n 's/^BARK_KEY="\(.*\)"$/\1/p' /etc/bark.conf | head -n 1)"
fi
if [ -z "$BARK_KEY" ] && [ -n "$CURRENT_BARK_KEY" ] && [ "$CURRENT_BARK_KEY" != "$PLACEHOLDER_BARK_KEY" ]; then
    warn "No new Bark key provided, keeping the existing configuration"
elif [ -z "$BARK_KEY" ]; then
    warn "No Bark key provided, you can fill it in later from the admin page"
    cat > /etc/bark.conf << EOF
BARK_SERVER="${BARK_SERVER}"
BARK_KEY="${PLACEHOLDER_BARK_KEY}"
EOF
    chmod 600 /etc/bark.conf
else
    cat > /etc/bark.conf << EOF
BARK_SERVER="${BARK_SERVER}"
BARK_KEY="${BARK_KEY}"
EOF
    chmod 600 /etc/bark.conf
fi
info "Bark configuration ready"

info "Creating hotspot profile (${AP_NAME})..."
nmcli c delete "VPS WiFi" 2>/dev/null || true
nmcli c delete "${AP_NAME}" 2>/dev/null || true
nmcli c add type wifi \
    ifname wlan0 \
    con-name "${AP_NAME}" \
    ssid "${AP_NAME}" \
    -- \
    wifi.mode ap \
    ipv4.method shared \
    ipv4.addresses 10.42.1.1/24 \
    connection.autoconnect no \
    connection.autoconnect-priority 0
info "Hotspot profile created: ${AP_NAME}"

if [ -n "$WIFI_SSID" ]; then
    info "Creating upstream Wi-Fi profile (${WIFI_SSID})..."
    nmcli c delete "$WIFI_SSID" 2>/dev/null || true
    nmcli c add type wifi \
        ifname wlan0 \
        con-name "$WIFI_SSID" \
        ssid "$WIFI_SSID" \
        -- \
        wifi-sec.key-mgmt wpa-psk \
        wifi-sec.psk "$WIFI_PASS" \
        connection.autoconnect yes \
        connection.autoconnect-priority 10
    info "Upstream Wi-Fi profile created"
else
    warn "No upstream Wi-Fi provided, the device will enter hotspot provisioning mode after reboot"
fi

info "Disabling cellular and SMS related profiles for gateway-only mode..."
while IFS=: read -r name type; do
    [ "$type" = "gsm" ] || continue
    nmcli c modify "$name" connection.autoconnect no 2>/dev/null || true
    nmcli c down "$name" 2>/dev/null || true
done < <(nmcli -t -f NAME,TYPE c show 2>/dev/null || true)

info "Registering services..."
systemctl daemon-reload
systemctl enable bark-notify.service
systemctl enable provision-watchdog.service
systemctl enable admin-panel.service
systemctl disable ModemManager.service 2>/dev/null || true
systemctl disable modem-watchdog.service 2>/dev/null || true
systemctl disable sms-forward.service 2>/dev/null || true
systemctl stop ModemManager.service 2>/dev/null || true
systemctl stop modem-watchdog.service 2>/dev/null || true
systemctl stop sms-forward.service 2>/dev/null || true
systemctl mask ModemManager.service 2>/dev/null || true
systemctl mask modem-watchdog.service 2>/dev/null || true
systemctl mask sms-forward.service 2>/dev/null || true
systemctl disable captive-portal.service 2>/dev/null || true
info "Services registered"

info "Restarting NetworkManager..."
systemctl restart NetworkManager
sleep 2

echo ""
echo "================================================"
echo "   Installation finished. Please reboot the device."
echo ""
if [ -n "$WIFI_SSID" ]; then
    echo "   After reboot it should reconnect to: ${WIFI_SSID}"
    echo "   Bark will notify you with the backend IP when the device is online."
else
    echo "   After reboot connect to hotspot: ${AP_NAME}"
    echo "   Open http://10.42.1.1/ if the captive portal does not pop up automatically."
fi
echo "================================================"
echo ""
