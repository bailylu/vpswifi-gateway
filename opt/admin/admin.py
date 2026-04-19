#!/usr/bin/env python3
"""vpswifi 管理后台 - STA 模式下监听 :80。"""

import html
import glob
import ipaddress
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 80
BARK_CONF = "/etc/bark.conf"
XRAY_CONF = "/usr/local/etc/xray/config.json"
APP_CONF = "/etc/vpswifi.conf"
PLACEHOLDER_BARK_KEY = "YOUR_BARK_KEY_HERE"
AP_NAME = "vpswifi"
CMD_ENV = os.environ.copy()
CMD_ENV["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
IP_INFO_CACHE = {"ts": 0, "data": None}
COUNTRY_NAMES_ZH = {
    "AU": "澳大利亚",
    "CA": "加拿大",
    "CN": "中国",
    "DE": "德国",
    "ES": "西班牙",
    "FR": "法国",
    "GB": "英国",
    "HK": "中国香港",
    "IN": "印度",
    "IT": "意大利",
    "JP": "日本",
    "KR": "韩国",
    "MO": "中国澳门",
    "MY": "马来西亚",
    "NL": "荷兰",
    "RU": "俄罗斯",
    "SG": "新加坡",
    "TH": "泰国",
    "TW": "中国台湾",
    "US": "美国",
    "VN": "越南",
}


def sh(cmd, timeout=8):
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=CMD_ENV,
        )
        return result.stdout.strip()
    except Exception:
        return ""


def run(args, timeout=8):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=CMD_ENV)
    except Exception:
        return None


def read_text(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read().strip()
    except Exception:
        return ""


def read_int(path):
    value = read_text(path)
    try:
        return int(value)
    except Exception:
        return 0


def format_mb(value_mb):
    return f"{value_mb:.0f} MB"


def format_freq(khz):
    if not khz:
        return "--"
    mhz = khz / 1000
    if mhz >= 1000:
        return f"{mhz / 1000:.2f} GHz"
    return f"{mhz:.0f} MHz"


def get_country_display(country_code, country_name, flag_emoji):
    country_code = (country_code or "").upper()
    zh_name = COUNTRY_NAMES_ZH.get(country_code)
    display_name = zh_name or country_name or country_code or ""
    prefix = f"{flag_emoji} " if flag_emoji else ""
    return f"{prefix}{display_name}".strip()


def get_exit_usage_hint(country_display):
    country_display = (country_display or "").strip()
    if "中国" in country_display:
        return "当前设备正在中国网络出口。人在美国或其他海外地区连入后，会从中国网络出网。"
    if "美国" in country_display:
        return "当前设备正在美国网络出口。人在中国或其他地区连入后，会从美国网络出网。"
    if country_display:
        return f"当前设备正在 {country_display} 网络出口。异地连入后，会从这里上网。"
    return "远程客户端连入后，会从这台设备当前所在网络出口上网。"


def build_vless_url(host, port, uuid, sni, public_key, short_id, label, network="tcp", ws_path="/proxy"):
    if network == "ws":
        query = urllib.parse.urlencode(
            {
                "encryption": "none",
                "security": "tls",
                "sni": sni or host,
                "type": "ws",
                "path": ws_path,
            }
        )
    else:
        query = urllib.parse.urlencode(
            {
                "encryption": "none",
                "flow": "xtls-rprx-vision",
                "security": "reality",
                "sni": sni,
                "fp": "chrome",
                "pbk": public_key,
                "sid": short_id,
                "type": "tcp",
            }
        )
    return f"vless://{uuid}@{host}:{port}?{query}#{label}"


def load_app_config():
    conf = {}
    try:
        with open(APP_CONF, encoding="utf-8") as handle:
            for line in handle:
                match = re.match(r'(\w+)="(.*)"', line.strip())
                if match:
                    conf[match.group(1)] = match.group(2)
    except Exception:
        pass
    return conf


def save_app_config(remote_host):
    remote_host = (remote_host or "").strip()
    with open(APP_CONF, "w", encoding="utf-8") as handle:
        handle.write(f'REMOTE_HOST="{remote_host}"\n')
    os.chmod(APP_CONF, 0o644)


def is_public_ip(ip_text):
    try:
        ip_obj = ipaddress.ip_address(ip_text)
    except Exception:
        return False
    if ip_obj.version != 4:
        return False
    if ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_reserved:
        return False
    if ip_obj.is_private:
        return False
    if ip_obj in ipaddress.ip_network("100.64.0.0/10"):
        return False
    return True


def fetch_public_ip_info(force=False):
    now = time.time()
    if not force and IP_INFO_CACHE["data"] and now - IP_INFO_CACHE["ts"] < 600:
        return IP_INFO_CACHE["data"]

    info = {
        "ip": "",
        "country": "",
        "location": "",
        "isp": "",
        "summary": "",
        "is_public": False,
    }
    try:
        req = urllib.request.Request(
            "https://ipwho.is/",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.load(resp)
        if data.get("success"):
            info["ip"] = data.get("ip", "")
            country_code = data.get("country_code", "")
            country_name = data.get("country", "")
            flag = (data.get("flag") or {}).get("emoji", "")
            region = data.get("region", "")
            city = data.get("city", "")
            info["country"] = get_country_display(country_code, country_name, flag)
            info["location"] = " / ".join([part for part in [region, city] if part])
            connection = data.get("connection") or {}
            info["isp"] = connection.get("isp") or connection.get("org") or ""
            summary_bits = [info["country"], info["location"], info["isp"]]
            info["summary"] = " · ".join([bit for bit in summary_bits if bit])
            info["is_public"] = is_public_ip(info["ip"])
    except Exception:
        pass

    IP_INFO_CACHE["ts"] = now
    IP_INFO_CACHE["data"] = info
    return info


def get_upnp_status():
    active = sh("systemctl is-active upnp-map.service 2>/dev/null")
    failed = sh("systemctl is-failed upnp-map.service 2>/dev/null")
    recent = sh("journalctl -u upnp-map.service -n 20 --no-pager 2>/dev/null")
    status = {
        "ok": False,
        "state": active or failed or "unknown",
        "label": "未知",
        "detail": "",
    }
    if active == "active":
        status["ok"] = True
        status["label"] = "自动映射成功"
        status["detail"] = "UPnP 已建立映射，仍建议从外网再做一次实际连接测试。"
        return status
    if failed == "failed":
        status["state"] = "failed"
        status["label"] = "自动映射失败"
        if "No valid UPNP Internet Gateway Device found" in recent or "not connected?" in recent:
            status["detail"] = "路由器当前没有提供可用的 UPnP 互联网网关，TCP 8443 很可能还没对外开放。"
        else:
            status["detail"] = "自动端口映射没有成功，可能需要在路由器里手动转发 TCP 8443。"
        return status
    if active == "inactive":
        status["state"] = "inactive"
        status["label"] = "尚未确认"
        status["detail"] = "还没有确认端口是否已映射，建议检查路由器的端口转发设置。"
        return status
    return status


def get_device_metrics():
    meminfo = {}
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                key, _, raw_value = line.partition(":")
                parts = raw_value.strip().split()
                if parts:
                    meminfo[key] = int(parts[0])
    except Exception:
        pass

    total_mb = meminfo.get("MemTotal", 0) / 1024
    available_mb = meminfo.get("MemAvailable", 0) / 1024
    used_mb = max(total_mb - available_mb, 0)

    loadavg = read_text("/proc/loadavg").split()[:3]
    loadavg_text = " / ".join(loadavg) if loadavg else "--"

    cores_text = sh("nproc 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null || true")
    try:
        cpu_cores = int(cores_text)
    except Exception:
        cpu_cores = 0

    current_freq = 0
    for path in (
        "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq",
        "/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_cur_freq",
    ):
        current_freq = read_int(path)
        if current_freq:
            break
    max_freq = read_int("/sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq")

    cpu_temps = []
    fallback_temps = []
    for zone in glob.glob("/sys/class/thermal/thermal_zone*"):
        zone_type = read_text(os.path.join(zone, "type")).lower()
        raw_temp = read_int(os.path.join(zone, "temp"))
        if not raw_temp:
            continue
        temp_c = raw_temp / 1000
        fallback_temps.append(temp_c)
        if "cpu" in zone_type:
            cpu_temps.append(temp_c)

    if cpu_temps:
        cpu_temp = max(cpu_temps)
    elif fallback_temps:
        cpu_temp = max(fallback_temps)
    else:
        cpu_temp = 0

    return {
        "cpu_cores": cpu_cores,
        "cpu_freq": format_freq(current_freq),
        "cpu_max_freq": format_freq(max_freq),
        "cpu_temp": f"{cpu_temp:.1f} C" if cpu_temp else "--",
        "memory_used": f"{format_mb(used_mb)} / {format_mb(total_mb)}" if total_mb else "--",
        "memory_available": format_mb(available_mb) if available_mb else "--",
        "loadavg": loadavg_text,
    }


def get_status():
    ip = sh("nmcli -g IP4.ADDRESS device show wlan0 | sed -n '1p' | cut -d/ -f1")
    uptime = sh("uptime -p")
    ssid = sh("LANG=C nmcli -t -f active,ssid d wifi | awk -F: '/^yes:/{print $2; exit}'")
    return {
        "ip": ip,
        "uptime": uptime,
        "ssid": ssid,
    }


def get_wifi_list():
    sh("nmcli d wifi rescan 2>/dev/null", timeout=10)
    raw = sh("nmcli -t -f SSID,SIGNAL,SECURITY d wifi list")
    nets = {}
    for line in raw.splitlines():
        parts = line.split(":")
        if len(parts) < 3:
            continue
        ssid = parts[0].strip()
        if not ssid:
            continue
        try:
            sig = int(parts[1])
        except Exception:
            sig = 0
        sec = parts[2].strip()
        if ssid not in nets or nets[ssid]["signal"] < sig:
            nets[ssid] = {"ssid": ssid, "signal": sig, "security": sec}
    return sorted(nets.values(), key=lambda item: -item["signal"])


def get_bark():
    conf = {}
    try:
        with open(BARK_CONF, encoding="utf-8") as handle:
            for line in handle:
                match = re.match(r'(\w+)="(.*)"', line.strip())
                if match:
                    conf[match.group(1)] = match.group(2)
    except Exception:
        pass
    conf["configured"] = bool(conf.get("BARK_KEY")) and conf.get("BARK_KEY") != PLACEHOLDER_BARK_KEY
    return conf


def save_bark(server, key):
    key = (key or "").strip()
    server = (server or "https://api.day.app").strip().rstrip("/")
    if not key:
        try:
            os.remove(BARK_CONF)
        except FileNotFoundError:
            pass
        return
    with open(BARK_CONF, "w", encoding="utf-8") as handle:
        handle.write(f'BARK_SERVER="{server}"\nBARK_KEY="{key}"\n')
    os.chmod(BARK_CONF, 0o600)


def test_bark(server, key):
    key = (key or "").strip()
    if not key or key == PLACEHOLDER_BARK_KEY:
        return ""
    url = f"{server.rstrip('/')}/{key}"
    title = urllib.parse.quote("vpswifi 测试")
    body = urllib.parse.quote("Bark 推送配置正常")
    return sh(f'curl -sS --max-time 8 "{url}/{title}/{body}"')


def modem_reset():
    def worker():
        run(["mmcli", "-m", "0", "--disable"], timeout=15)
        threading.Event().wait(5)
        run(["mmcli", "-m", "0", "--enable"], timeout=15)

    threading.Thread(target=worker, daemon=True).start()


def connection_exists(name):
    result = run(["nmcli", "-t", "-f", "NAME", "c", "show"], timeout=10)
    if result is None or result.returncode != 0:
        return False
    return any(line.strip() == name for line in result.stdout.splitlines())


def connect_wifi(ssid, psk):
    ssid = (ssid or "").strip()
    if not ssid:
        raise ValueError("SSID 不能为空")
    if connection_exists(ssid):
        run(["nmcli", "c", "delete", ssid], timeout=15)

    cmd = [
        "nmcli",
        "c",
        "add",
        "type",
        "wifi",
        "ifname",
        "wlan0",
        "con-name",
        ssid,
        "ssid",
        ssid,
        "connection.autoconnect",
        "yes",
        "connection.autoconnect-priority",
        "10",
    ]
    if psk:
        cmd += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", psk]

    result = run(cmd, timeout=20)
    if result is None or result.returncode != 0:
        detail = ""
        if result is not None:
            detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(detail or "创建 WiFi 配置失败")

    threading.Thread(target=lambda: run(["nmcli", "c", "up", ssid], timeout=30), daemon=True).start()
    return result.stdout.strip()


def parse_public_key(private_key):
    if not private_key:
        return ""
    result = run(["xray", "x25519", "-i", private_key], timeout=12)
    if result is None or result.returncode != 0:
        return ""
    for pattern in (r"PublicKey:\s*(\S+)", r"Password \(PublicKey\):\s*(\S+)"):
        match = re.search(pattern, result.stdout)
        if match:
            return match.group(1).strip()
    return ""


def generate_qr_svg(text):
    if not text:
        return ""
    result = run(["qrencode", "-t", "SVG", "-m", "1", "-s", "6", "-o", "-", text], timeout=12)
    if result is None or result.returncode != 0:
        return ""
    svg = result.stdout.strip()
    svg = re.sub(r"<\?xml[^>]*\?>", "", svg)
    svg = re.sub(r"<!DOCTYPE[^>]*>", "", svg)
    return svg


def get_xray_info():
    app_conf = load_app_config()
    public_ip = fetch_public_ip_info()
    upnp = get_upnp_status()
    info = {
        "installed": os.path.exists(XRAY_CONF),
        "active": sh("systemctl is-active xray 2>/dev/null") == "active",
        "enabled": sh("systemctl is-enabled xray 2>/dev/null"),
        "port": "",
        "uuid": "",
        "sni": "",
        "short_id": "",
        "private_key": "",
        "public_key": "",
        "remote_host": "",
        "remote_source": "",
        "remote_share_url": "",
        "local_share_url": "",
        "upnp": upnp,
        "network": "",
        "ws_path": "",
        "remote_port": "",
        "mode_label": "",
        "remote_host_label": "",
        "remote_host_hint": "",
        "remote_qr_hint": "",
        "local_hint": "",
        "show_upnp": True,
    }
    if not info["installed"]:
        return info

    try:
        with open(XRAY_CONF, encoding="utf-8") as handle:
            config = json.load(handle)
    except Exception:
        return info

    inbounds = config.get("inbounds") or []
    inbound = next((item for item in inbounds if item.get("protocol") == "vless"), inbounds[0] if inbounds else {})
    settings = inbound.get("settings") or {}
    stream = inbound.get("streamSettings") or {}
    reality = stream.get("realitySettings") or {}
    clients = settings.get("clients") or []
    first_client = clients[0] if clients else {}
    server_names = reality.get("serverNames") or []
    short_ids = reality.get("shortIds") or []

    # 检测传输协议类型（tcp/ws）
    network_type = stream.get("network", "tcp")
    ws_path = (stream.get("wsSettings") or {}).get("path", "/proxy")

    info["port"] = str(inbound.get("port", ""))
    info["uuid"] = first_client.get("id", "")
    info["sni"] = server_names[0] if server_names else ""
    info["short_id"] = short_ids[0] if short_ids else ""
    info["private_key"] = reality.get("privateKey", "")
    info["public_key"] = parse_public_key(info["private_key"])
    info["network"] = network_type
    info["ws_path"] = ws_path

    if network_type == "ws":
        info["mode_label"] = "Cloudflare Tunnel + VLESS / WS / TLS"
        info["remote_host_label"] = "Cloudflare 接入域名"
        info["remote_host_hint"] = "当前方案通过 Cloudflare Tunnel 转发。这里应填写已经接入 Cloudflare 的域名，下面的远程二维码也会使用这个域名生成。"
        info["remote_qr_hint"] = "这张码给异地客户端使用。扫码后，流量会从这台设备当前所在网络出口上网。"
        info["local_hint"] = "当前为 Cloudflare Tunnel 模式，不提供局域网直连二维码，这是正常的。"
        info["show_upnp"] = False
    else:
        info["mode_label"] = "公网直连 + VLESS / Reality"
        info["remote_host_label"] = "远程接入域名 / IP"
        info["remote_host_hint"] = "推荐填写 DDNS 域名；留空时会使用当前公网 IP 生成远程二维码。"
        info["remote_qr_hint"] = "这张码给异地客户端使用。前提是 DDNS、端口转发或公网入口已经打通。"
        info["local_hint"] = "仅用于和这台设备处在同一局域网时临时测试，不适合异地使用。"

    # 局域网二维码：WebSocket 模式无法用 IP 直连（无 TLS），跳过
    if network_type != "ws":
        host = get_status().get("ip")
        if host and info["uuid"] and info["port"] and info["public_key"]:
            info["local_share_url"] = build_vless_url(
                host,
                info["port"],
                info["uuid"],
                info["sni"],
                info["public_key"],
                info["short_id"],
                "WiFi-Local",
                network=network_type,
                ws_path=ws_path,
            )

    remote_host = (app_conf.get("REMOTE_HOST") or "").strip()
    if network_type == "ws":
        if remote_host:
            info["remote_host"] = remote_host
            info["remote_source"] = "Cloudflare Tunnel 域名"
        else:
            info["remote_source"] = "未设置 Cloudflare 域名"
    else:
        if remote_host:
            info["remote_host"] = remote_host
            info["remote_source"] = "手动填写"
        else:
            info["remote_host"] = public_ip.get("ip", "")
            info["remote_source"] = "当前公网 IP"

    # WebSocket 模式通过 Cloudflare 走 443 端口
    remote_port = "443" if network_type == "ws" else info["port"]
    remote_sni = info["remote_host"] if network_type == "ws" else info["sni"]
    info["remote_port"] = remote_port

    if info["remote_host"] and info["uuid"]:
        info["remote_share_url"] = build_vless_url(
            info["remote_host"],
            remote_port,
            info["uuid"],
            remote_sni,
            info["public_key"],
            info["short_id"],
            "WiFi-Remote",
            network=network_type,
            ws_path=ws_path,
        )
    return info


def restart_xray():
    result = run(["systemctl", "restart", "xray"], timeout=20)
    return result is not None and result.returncode == 0


def render_page(content):
    return f"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>vpswifi 管理</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,system-ui,sans-serif;background:#0f172a;color:#e2e8f0;min-height:100vh}}
.topbar{{background:#1e293b;padding:.8rem 1.2rem;display:flex;align-items:center;gap:.8rem;
  border-bottom:1px solid #334155;position:sticky;top:0;z-index:10}}
.topbar h1{{font-size:1rem;font-weight:700;color:#93c5fd}}
.dot{{width:8px;height:8px;border-radius:50%;background:#10b981;animation:pulse 2s infinite}}
@keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.4}}}}
.main{{padding:1rem;max-width:800px;margin:0 auto;display:flex;flex-direction:column;gap:1rem}}
.card{{background:#1e293b;border-radius:12px;overflow:hidden}}
.card-header{{padding:.7rem 1rem;background:#162032;font-size:.8rem;font-weight:600;
  color:#93c5fd;text-transform:uppercase;letter-spacing:.05em;display:flex;justify-content:space-between;align-items:center;gap:.5rem}}
.card-body{{padding:1rem}}
.stat-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:.6rem}}
.stat{{background:#0f172a;border-radius:8px;padding:.7rem;}}
.stat-label{{font-size:.7rem;color:#64748b;margin-bottom:.2rem}}
.stat-value{{font-size:.95rem;font-weight:600;color:#e2e8f0;word-break:break-all}}
.wifi-item{{padding:.6rem .7rem;border-bottom:1px solid #1e293b;display:flex;
  align-items:center;gap:.6rem;cursor:pointer}}
.wifi-item:last-child{{border-bottom:0}}
.wifi-item:hover{{background:#162032}}
.wifi-name{{flex:1;font-size:.9rem;word-break:break-all}}
.wifi-sig{{font-size:.75rem;color:#64748b}}
.wifi-sec{{font-size:.7rem;color:#f59e0b;background:#f59e0b22;padding:.1rem .4rem;border-radius:4px}}
input,button,select{{border-radius:8px;border:0;font-size:.9rem;outline:0}}
input,select{{background:#0f172a;color:#e2e8f0;border:1px solid #334155;padding:.6rem .8rem;width:100%}}
button{{background:#3b82f6;color:#fff;font-weight:600;cursor:pointer;padding:.6rem 1.2rem}}
button:hover{{background:#2563eb}}
button.sec{{background:#334155}}button.sec:hover{{background:#475569}}
.form-row{{display:flex;gap:.5rem;margin-top:.6rem}}
.form-row input{{flex:1}}
.badge{{display:inline-block;padding:.15rem .5rem;border-radius:4px;font-size:.72rem;font-weight:600}}
.badge-ok{{background:#10b98133;color:#10b981}}
.badge-warn{{background:#f59e0b33;color:#f59e0b}}
.badge-err{{background:#ef444433;color:#f87171}}
.toast{{position:fixed;bottom:1.5rem;left:50%;transform:translateX(-50%);
  background:#1e293b;border:1px solid #334155;border-radius:10px;padding:.7rem 1.2rem;
  font-size:.85rem;z-index:99;opacity:0;transition:opacity .3s;pointer-events:none}}
.toast.show{{opacity:1}}
.empty{{color:#475569;font-size:.85rem;padding:.5rem 0;text-align:center}}
.mono{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.82rem}}
.hint{{font-size:.75rem;color:#64748b;line-height:1.5;margin-top:.5rem}}
.qr-box{{background:#fff;border-radius:14px;padding:10px;display:inline-flex;align-items:center;justify-content:center}}
.qr-box svg{{display:block;width:220px;height:220px}}
</style></head>
<body>
<div class="topbar"><div class="dot"></div><h1>vpswifi 管理</h1>
  <span id="clock" style="margin-left:auto;font-size:.8rem;color:#64748b"></span></div>
<div class="main">{content}</div>
<div class="toast" id="toast"></div>
<script>
function escapeHtml(value){{
  return String(value ?? '').replace(/[&<>"']/g, function(ch){{
    return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[ch];
  }});
}}
function toast(msg, ok=true){{
  const t=document.getElementById('toast');
  t.textContent=msg; t.style.borderColor=ok?'#10b981':'#ef4444';
  t.classList.add('show'); setTimeout(()=>t.classList.remove('show'),3000);
}}
setInterval(()=>{{
  const d=new Date();
  document.getElementById('clock').textContent=d.toLocaleTimeString('zh-CN');
}},1000);
function selectWifi(ssid, secured){{
  document.getElementById('wifi-ssid-input').value=ssid;
  document.getElementById('wifi-psk-row').style.display=secured?'flex':'none';
  document.getElementById('wifi-psk-input').value='';
  document.getElementById('wifi-form').style.display='block';
  document.getElementById('wifi-ssid-label').textContent=ssid;
}}
async function connectWifi(){{
  const ssid=document.getElementById('wifi-ssid-input').value;
  const psk=document.getElementById('wifi-psk-input').value;
  toast('正在连接，页面将短暂断开...');
  const r = await fetch('/api/wifi/connect',{{method:'POST',
    headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{ssid,psk}})}});
  const d = await r.json();
  if(!d.ok) toast(d.error || '连接失败', false);
}}
async function saveBark(){{
  const url=document.getElementById('bark-url').value.trim();
  let server='https://api.day.app',key='';
  const m=url.match(/^(https?:\/\/[^/]+)\/([A-Za-z0-9_\-]+)\/?/);
  if(m){{server=m[1];key=m[2];}}else{{key=url;}}
  const r=await fetch('/api/bark',{{method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{server,key}})}});
  const d=await r.json();
  toast(d.ok?'Bark 配置已保存':'保存失败',d.ok);
}}
async function saveRemoteHost(){{
  const host=document.getElementById('remote-host').value.trim();
  const r=await fetch('/api/remote',{{method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{remote_host:host}})}});
  const d=await r.json();
  toast(d.ok?'远程接入域名已保存':'保存失败', d.ok);
  if(d.ok) setTimeout(()=>location.reload(), 800);
}}
async function testBark(){{
  toast('发送测试通知...');
  const r=await fetch('/api/bark/test',{{method:'POST'}});
  const d=await r.json();
  toast(d.ok?'测试通知已发送':'发送失败，请检查 Key',d.ok);
}}
async function restartXray(){{
  toast('正在重启 Xray...');
  const r=await fetch('/api/xray/restart',{{method:'POST'}});
  const d=await r.json();
  toast(d.ok?'Xray 已重启':'Xray 重启失败', d.ok);
  if(d.ok) setTimeout(()=>location.reload(), 1500);
}}
async function copyShareUrl(){{
  const el = document.getElementById('share-url');
  if(!el) return;
  try {{
    await navigator.clipboard.writeText(el.value);
    toast('分享链接已复制');
  }} catch (e) {{
    el.select();
    document.execCommand('copy');
    toast('分享链接已复制');
  }}
}}
</script></body></html>"""


def build_dashboard():
    status = get_status()
    public_ip = fetch_public_ip_info()
    device = get_device_metrics()
    bark = get_bark()
    wifi_list = get_wifi_list()
    xray = get_xray_info()
    exit_usage_hint = (
        get_exit_usage_hint(public_ip["country"])
        + " 设备放在中国时，适合你在美国连回中国；设备放在美国时，适合你在中国连回美国。"
    )

    status_card = f"""<div class="card">
  <div class="card-header">设备状态</div>
  <div class="card-body">
    <div class="stat-grid">
      <div class="stat"><div class="stat-label">本机 IP</div><div class="stat-value">{status['ip'] or '--'}</div></div>
      <div class="stat"><div class="stat-label">公网 IP</div><div class="stat-value">{html.escape(public_ip['ip'] or '--')}</div></div>
      <div class="stat"><div class="stat-label">国家/地区</div><div class="stat-value">{html.escape(public_ip['country'] or '--')}</div></div>
      <div class="stat"><div class="stat-label">IP 所在地</div><div class="stat-value">{html.escape(public_ip['location'] or '--')}</div></div>
      <div class="stat"><div class="stat-label">网络运营商</div><div class="stat-value">{html.escape(public_ip['isp'] or '--')}</div></div>
      <div class="stat"><div class="stat-label">运行时长</div><div class="stat-value">{status['uptime'] or '--'}</div></div>
      <div class="stat"><div class="stat-label">已连 WiFi</div><div class="stat-value">{html.escape(status['ssid'] or '--')}</div></div>
    </div>
  </div>
</div>"""

    device_card = f"""<div class="card">
  <div class="card-header">设备信息</div>
  <div class="card-body">
    <div class="stat-grid">
      <div class="stat"><div class="stat-label">CPU 核心</div><div class="stat-value">{device['cpu_cores'] or '--'}</div></div>
      <div class="stat"><div class="stat-label">当前频率</div><div class="stat-value">{device['cpu_freq']}</div></div>
      <div class="stat"><div class="stat-label">最高频率</div><div class="stat-value">{device['cpu_max_freq']}</div></div>
      <div class="stat"><div class="stat-label">CPU 温度</div><div class="stat-value">{device['cpu_temp']}</div></div>
      <div class="stat"><div class="stat-label">内存使用</div><div class="stat-value">{device['memory_used']}</div></div>
      <div class="stat"><div class="stat-label">可用内存</div><div class="stat-value">{device['memory_available']}</div></div>
      <div class="stat"><div class="stat-label">系统负载</div><div class="stat-value">{device['loadavg']}</div></div>
    </div>
  </div>
</div>"""

    xray_badge = '<span class="badge badge-ok">运行中</span>' if xray["active"] else '<span class="badge badge-err">未运行</span>'
    upnp_badge_class = "badge-ok" if xray["upnp"]["ok"] else "badge-warn"
    if xray["upnp"]["state"] == "failed":
        upnp_badge_class = "badge-err"
    xray_body = '<div class="empty">未检测到 Xray 配置</div>'
    if xray["installed"]:
        share_block = ""
        if xray["local_share_url"]:
            share_block = f"""<div style="margin-top:1rem">
  <div class="stat-label">局域网临时测试链接</div>
  <input id="share-url" class="mono" readonly value="{html.escape(xray['local_share_url'], quote=True)}">
  <div class="form-row">
    <button onclick="copyShareUrl()">复制链接</button>
    <button class="sec" onclick="restartXray()">重启 Xray</button>
  </div>
  <div class="hint">{html.escape(xray['local_hint'] or '仅用于同一局域网内调试，不适合异地使用。')}</div>
</div>"""
        else:
            share_block = f"""<div style="margin-top:1rem">
  <div class="form-row"><button class="sec" onclick="restartXray()">重启 Xray</button></div>
  <div class="hint">{html.escape(xray['local_hint'] or '当前没有可用的局域网测试链接。')}</div>
</div>"""
        remote_block = f"""<div style="margin-top:1rem">
  <div class="stat-label">{html.escape(xray['remote_host_label'] or '远程接入域名 / IP')}</div>
  <input id="remote-host" class="mono" value="{html.escape(xray['remote_host'] or '', quote=True)}" placeholder="例如 home.example.com">
  <div class="form-row">
    <button onclick="saveRemoteHost()">保存远程接入域名</button>
  </div>
  <div class="hint">{html.escape(xray['remote_host_hint'] or '')}</div>
  <div class="hint">当前取值来源：{html.escape(xray['remote_source'] or '--')}</div>
</div>"""
        remote_qr_block = ""
        if xray["remote_share_url"]:
            remote_qr = generate_qr_svg(xray["remote_share_url"])
            remote_qr_block = f"""<div style="margin-top:1rem">
  <div class="stat-label">远程连接二维码</div>
  <input class="mono" readonly value="{html.escape(xray['remote_share_url'], quote=True)}">
  <div style="margin-top:.9rem">
    {'<div class="qr-box">' + remote_qr + '</div>' if remote_qr else '<div class="hint">未安装二维码依赖时不会显示二维码。</div>'}
  </div>
  <div class="hint">{html.escape(xray['remote_qr_hint'] or exit_usage_hint)}</div>
</div>"""
        xray_stats = f"""<div class="stat"><div class="stat-label">服务状态</div><div class="stat-value">{xray_badge}</div></div>
  <div class="stat"><div class="stat-label">远程接入方案</div><div class="stat-value">{html.escape(xray['mode_label'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">当前出口国家/地区</div><div class="stat-value">{html.escape(public_ip['country'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">当前出口所在地</div><div class="stat-value">{html.escape(public_ip['location'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">{html.escape(xray['remote_host_label'] or '远程接入域名 / IP')}</div><div class="stat-value mono">{html.escape(xray['remote_host'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">客户端外部端口</div><div class="stat-value mono">{html.escape(xray['remote_port'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">设备本地端口</div><div class="stat-value mono">{html.escape(xray['port'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">UUID</div><div class="stat-value mono">{html.escape(xray['uuid'] or '--')}</div></div>"""
        if xray["network"] == "ws":
            xray_stats += f"""
  <div class="stat"><div class="stat-label">WebSocket 路径</div><div class="stat-value mono">{html.escape(xray['ws_path'] or '--')}</div></div>"""
        else:
            xray_stats += f"""
  <div class="stat"><div class="stat-label">SNI</div><div class="stat-value mono">{html.escape(xray['sni'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">Short ID</div><div class="stat-value mono">{html.escape(xray['short_id'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">Public Key</div><div class="stat-value mono">{html.escape(xray['public_key'] or '--')}</div></div>
  <div class="stat"><div class="stat-label">端口映射状态</div><div class="stat-value"><span class="badge {upnp_badge_class}">{html.escape(xray['upnp']['label'])}</span></div></div>"""
        xray_body = f"""<div class="stat-grid">
  {xray_stats}
</div>
<div class="hint">{html.escape(exit_usage_hint)}</div>
{f'<div class="hint">{html.escape(xray["upnp"]["detail"])}</div>' if xray["show_upnp"] and xray["upnp"]["detail"] else ''}
{remote_block}
{remote_qr_block}
{share_block}"""

    xray_card = f"""<div class="card">
  <div class="card-header">Xray / VLESS 远程访问</div>
  <div class="card-body">{xray_body}</div>
</div>"""

    wifi_items = []
    for wifi in wifi_list:
        ssid_js = html.escape(json.dumps(wifi["ssid"]), quote=True)
        secured_js = "true" if bool(wifi["security"]) else "false"
        lock_badge = '<span class="wifi-sec">已加密</span>' if wifi["security"] else ""
        wifi_items.append(
            f"""<div class="wifi-item" onclick='selectWifi({ssid_js}, {secured_js})'>
  <span class="wifi-name">{html.escape(wifi['ssid'])}</span>
  <span class="wifi-sig">{wifi['signal']}%</span>
  {lock_badge}
</div>"""
        )
    bark_url_val = ""
    if bark.get("configured"):
        bark_url_val = f"{bark.get('BARK_SERVER', 'https://api.day.app')}/{bark.get('BARK_KEY', '')}"

    wifi_card = f"""<div class="card">
  <div class="card-header">WiFi 管理</div>
  <div class="card-body" style="padding:0">
    {''.join(wifi_items) if wifi_items else '<div class="empty" style="padding:.8rem">扫描中...</div>'}
    <div id="wifi-form" style="display:none;padding:1rem;border-top:1px solid #334155">
      <div style="font-size:.85rem;color:#93c5fd;margin-bottom:.6rem">连接：<b id="wifi-ssid-label"></b></div>
      <input type="hidden" id="wifi-ssid-input">
      <div id="wifi-psk-row" class="form-row" style="display:none">
        <input type="password" id="wifi-psk-input" placeholder="WiFi 密码">
      </div>
      <div class="form-row" style="margin-top:.6rem">
        <button onclick="connectWifi()">连接</button>
        <button class="sec" onclick="document.getElementById('wifi-form').style.display='none'">取消</button>
      </div>
      <div class="hint">切换后页面会短暂断开，约 30 秒后用新 IP 重新访问。</div>
    </div>
  </div>
</div>"""

    bark_card = f"""<div class="card">
  <div class="card-header">Bark 推送配置</div>
  <div class="card-body">
    <input type="text" id="bark-url" placeholder="https://api.day.app/YOUR_KEY/" value="{html.escape(bark_url_val)}">
    <div class="form-row" style="margin-top:.6rem">
      <button onclick="saveBark()">保存</button>
      <button class="sec" onclick="testBark()">发送测试</button>
    </div>
    <div class="hint">留空并保存即可关闭 Bark 推送。</div>
  </div>
</div>"""

    return render_page(status_card + device_card + xray_card + wifi_card + bark_card)


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _html(self, body):
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/status":
            self._json(get_status())
            return
        if self.path == "/api/wifi":
            self._json(get_wifi_list())
            return
        if self.path == "/api/bark":
            self._json(get_bark())
            return
        if self.path == "/api/remote":
            self._json(load_app_config())
            return
        if self.path == "/api/xray":
            self._json(get_xray_info())
            return
        self._html(build_dashboard())

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode() if length else "{}"
        try:
            body = json.loads(raw) if raw else {}
        except Exception:
            body = {}

        if self.path == "/api/wifi/connect":
            try:
                connect_wifi(body.get("ssid", ""), body.get("psk", ""))
                self._json({"ok": True})
            except Exception as exc:
                self._json({"ok": False, "error": str(exc)}, 400)
            return

        if self.path == "/api/bark":
            try:
                save_bark(body.get("server", "https://api.day.app"), body.get("key", ""))
                self._json({"ok": True})
            except Exception as exc:
                self._json({"ok": False, "error": str(exc)}, 400)
            return

        if self.path == "/api/remote":
            try:
                save_app_config(body.get("remote_host", ""))
                self._json({"ok": True})
            except Exception as exc:
                self._json({"ok": False, "error": str(exc)}, 400)
            return

        if self.path == "/api/bark/test":
            bark = get_bark()
            raw_result = test_bark(
                bark.get("BARK_SERVER", "https://api.day.app"),
                bark.get("BARK_KEY", ""),
            )
            self._json({"ok": '"code":200' in raw_result, "raw": raw_result})
            return

        if self.path == "/api/xray/restart":
            self._json({"ok": restart_xray()})
            return

        self._json({"ok": False}, 404)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    print(f"Admin panel on :{PORT}")
    server.serve_forever()
