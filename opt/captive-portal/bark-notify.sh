#!/bin/bash
CONF=/etc/bark.conf
APP_CONF=/etc/vpswifi.conf
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
PYTHON_BIN="$(command -v python3 2>/dev/null || command -v python3.9 2>/dev/null || true)"
# Clear failure marker since we are online
rm -f /var/lib/captive-portal/last_failed 2>/dev/null

[ -r "$CONF" ] || exit 0
. "$CONF"
[ -n "$PYTHON_BIN" ] || exit 0
[ -n "$BARK_KEY" ] || exit 0
[ "$BARK_KEY" != "YOUR_BARK_KEY_HERE" ] || exit 0
[ -n "$BARK_SERVER" ] || BARK_SERVER="https://api.day.app"

for i in $(seq 1 30); do
  IP=$(nmcli -g IP4.ADDRESS device show wlan0 2>/dev/null | sed -n '1p' | cut -d/ -f1)
  SSID=$(nmcli -t -f active,ssid d wifi | awk -F: '$1=="yes"{print $2;exit}')
  XRAY_STATE=$(systemctl is-active xray 2>/dev/null || true)
  REMOTE_HOST=""
  if [ -r "$APP_CONF" ]; then
    REMOTE_HOST=$(sed -n 's/^REMOTE_HOST="\(.*\)"$/\1/p' "$APP_CONF" | head -n 1)
  fi
  if [ -z "$REMOTE_HOST" ]; then
    REMOTE_HOST=$(curl -s --max-time 5 https://api.ipify.org 2>/dev/null || true)
  fi
  XRAY_PORT=$("$PYTHON_BIN" - <<'PY'
import json
try:
    with open("/usr/local/etc/xray/config.json", encoding="utf-8") as f:
        cfg = json.load(f)
    inbounds = cfg.get("inbounds") or []
    print(inbounds[0].get("port", ""))
except Exception:
    pass
PY
)
  if [ -n "$IP" ] && [ "$IP" != "10.42.1.1" ]; then
    TITLE=$("$PYTHON_BIN" -c "import urllib.parse;print(urllib.parse.quote('vpswifi 已联网', safe=''))")
    BODY_TEXT="SSID:${SSID}
后台 IP：${IP}
后台管理：http://${IP}"
    if [ "$XRAY_STATE" = "active" ] && [ -n "$XRAY_PORT" ]; then
      BODY_TEXT="${BODY_TEXT}
Xray：运行中（端口 ${XRAY_PORT}）"
    fi
    if [ -n "$REMOTE_HOST" ] && [ -n "$XRAY_PORT" ]; then
      BODY_TEXT="${BODY_TEXT}
远程入口：${REMOTE_HOST}:${XRAY_PORT}"
    fi
    BODY_TEXT="${BODY_TEXT}
后台可查看二维码"
    BODY=$("$PYTHON_BIN" -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1], safe=''))" "$BODY_TEXT")
    curl -sS --max-time 10 "${BARK_SERVER%/}/${BARK_KEY}/${TITLE}/${BODY}" > /tmp/bark.log 2>&1
    echo "bark sent: $IP"
    exit 0
  fi
  sleep 2
done
echo "bark: wlan0 STA not ready" >&2
exit 1
