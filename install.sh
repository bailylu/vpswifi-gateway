#!/bin/bash
# vpswifi-gateway 一键安装脚本
# 适用平台：高通 410 / OpenStick 类随身 WiFi，已刷 ARM Debian/Ubuntu
# 用法：bash install.sh [BARK_SERVER] [BARK_KEY] [WIFI_SSID] [WIFI_PASS]
#   BARK_SERVER 示例：https://api.day.app
#   BARK_KEY    示例：AbCdEfGhIjKlMn

set -e

BARK_SERVER="${1:-https://api.day.app}"
BARK_KEY="${2:-}"
WIFI_SSID="${3:-}"
WIFI_PASS="${4:-}"
PLACEHOLDER_BARK_KEY="YOUR_BARK_KEY_HERE"
AP_NAME="vpswifi"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; exit 1; }

[ "$(id -u)" = "0" ] || error "请用 root 运行：sudo bash install.sh"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo ""
echo "================================================"
echo "   vpswifi 配网 & 管理系统 一键安装"
echo "================================================"
echo ""

# ── 1. 依赖检查与安装 ────────────────────────────────
info "检查依赖..."
MISSING=""
PYTHON_BIN="$(command -v python3 2>/dev/null || command -v python3.9 2>/dev/null || true)"
for cmd in nmcli curl mmcli qrencode; do
    command -v $cmd >/dev/null 2>&1 || MISSING="$MISSING $cmd"
done
if [ -z "$PYTHON_BIN" ]; then
    MISSING="$MISSING python3"
fi
if [ -n "$MISSING" ]; then
    warn "安装缺失依赖：$MISSING"
    apt-get update -qq
    apt-get install -y -qq python3 curl network-manager modemmanager qrencode
fi
PYTHON_BIN="$(command -v python3 2>/dev/null || command -v python3.9 2>/dev/null || true)"
[ -n "$PYTHON_BIN" ] || error "未找到可用 Python 解释器（python3 / python3.9）"
info "依赖就绪"
info "使用 Python: ${PYTHON_BIN}"

# ── 1.5. 避免系统 dnsmasq 抢占热点 DHCP 端口 ─────────
if systemctl list-unit-files dnsmasq.service >/dev/null 2>&1; then
    info "关闭系统 dnsmasq，避免与热点 DHCP 冲突..."
    systemctl stop dnsmasq.service 2>/dev/null || true
    systemctl disable dnsmasq.service 2>/dev/null || true
fi

# ── 2. 复制程序文件 ───────────────────────────────────
info "复制程序文件..."
mkdir -p /opt/captive-portal /opt/admin
mkdir -p /etc/NetworkManager/dispatcher.d
mkdir -p /etc/NetworkManager/dnsmasq-shared.d
mkdir -p /var/lib/captive-portal

cp "$SCRIPT_DIR/opt/captive-portal/"*.sh /opt/captive-portal/
cp "$SCRIPT_DIR/opt/captive-portal/"*.py /opt/captive-portal/
cp "$SCRIPT_DIR/opt/admin/admin.py"       /opt/admin/
cp "$SCRIPT_DIR/etc/NetworkManager/dispatcher.d/99-portal" \
      /etc/NetworkManager/dispatcher.d/99-portal
cp "$SCRIPT_DIR/etc/NetworkManager/dnsmasq-shared.d/captive.conf" \
      /etc/NetworkManager/dnsmasq-shared.d/captive.conf
cp "$SCRIPT_DIR/etc/systemd/system/"*.service /etc/systemd/system/

chmod +x /opt/captive-portal/*.sh
chmod +x /etc/NetworkManager/dispatcher.d/99-portal

# SMS 转发脚本
if [ -f "$SCRIPT_DIR/sms_forwarder.sh" ]; then
    cp "$SCRIPT_DIR/sms_forwarder.sh" /root/sms_forwarder.sh
    chmod +x /root/sms_forwarder.sh
fi
touch /var/log/sms-forward.log
info "文件复制完成"

# ── 4. Bark 配置 ──────────────────────────────────────
info "写入 Bark 配置..."
CURRENT_BARK_KEY=""
if [ -r /etc/bark.conf ]; then
    CURRENT_BARK_KEY="$(sed -n 's/^BARK_KEY="\(.*\)"$/\1/p' /etc/bark.conf | head -n 1)"
fi
if [ -z "$BARK_KEY" ] && [ -n "$CURRENT_BARK_KEY" ] && [ "$CURRENT_BARK_KEY" != "$PLACEHOLDER_BARK_KEY" ]; then
    warn "未提供 BARK_KEY，保留现有 Bark 配置"
elif [ -z "$BARK_KEY" ]; then
    warn "未提供 BARK_KEY，安装后请在后台管理页面配置"
    BARK_KEY="$PLACEHOLDER_BARK_KEY"
    cat > /etc/bark.conf << EOF
BARK_SERVER="${BARK_SERVER}"
BARK_KEY="${BARK_KEY}"
EOF
    chmod 600 /etc/bark.conf
else
    cat > /etc/bark.conf << EOF
BARK_SERVER="${BARK_SERVER}"
BARK_KEY="${BARK_KEY}"
EOF
    chmod 600 /etc/bark.conf
fi
info "Bark 配置已写入"

# ── 5. NM 热点 profile ────────────────────────────────
info "创建热点 profile (${AP_NAME})..."
# 清理旧版本遗留的热点名称，便于从历史版本无缝升级到 vpswifi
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
info "热点 profile 就绪（SSID: ${AP_NAME}，开放无密码）"

# ── 6. 上行 WiFi profile（可选）──────────────────────
if [ -n "$WIFI_SSID" ]; then
    info "创建上行 WiFi profile (${WIFI_SSID})..."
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
    info "上行 WiFi 配置完成"
else
    warn "未提供上行 WiFi，首次启动将进入热点配网模式"
fi

# ── 7. systemd 服务 ───────────────────────────────────
info "注册系统服务..."
systemctl daemon-reload
systemctl enable bark-notify.service
systemctl enable provision-watchdog.service
systemctl enable modem-watchdog.service
systemctl enable admin-panel.service
systemctl enable sms-forward.service
# captive-portal 由 NM dispatcher 按需启停，不 enable
systemctl disable captive-portal.service 2>/dev/null || true
info "服务注册完成"

# ── 8. 重启 NetworkManager 使配置生效 ────────────────
info "重启 NetworkManager..."
systemctl restart NetworkManager
sleep 2
info "NetworkManager 已重启"

echo ""
echo "================================================"
echo "   安装完成！请执行 reboot 重启设备"
echo ""
if [ -n "$WIFI_SSID" ]; then
echo "   重启后设备将自动连接「${WIFI_SSID}」"
echo "   联网成功后会收到 Bark 推送，点击链接进入后台"
else
echo "   重启后手机连接热点「${AP_NAME}」（无密码）"
echo "   自动弹出配网页面，填入 WiFi 和 Bark 信息即可"
fi
echo "================================================"
echo ""
