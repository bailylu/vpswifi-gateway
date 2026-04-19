# vpswifi-gateway

为 OpenStick / 高通 410 类随身 WiFi 设备准备的独立配网与管理项目。

这套方案的目标很直接：设备开机优先连接已保存的上游 WiFi；如果连接失败，就自动切到开放热点 `vpswifi`，让手机通过门户页面重新配网；联网后再切回后台管理模式，提供 WiFi 管理、Bark 推送、设备状态、公网 IP 归属地，以及 Xray / VLESS 远程接入二维码。

它来自一套已经实机跑通的部署版本，但这里被整理成了一个更适合单独发布和复用的新项目。

## 项目定位

- 面向 `WiFi 网关 + 配网门户 + 后台管理` 场景
- 重点解决“首次配网、错误密码回退、重启自动恢复”这三件事
- 适合放在家里、办公室或异地，作为一个长期在线的小型网络出口设备
- 可选接入 `Xray + Cloudflare Tunnel` 或 `Xray + DDNS / Reality`

## 和 suishenwifi 的区别

这个仓库不是简单改名版，它更偏向“轻量、稳定、远程友好”的使用方式：

- 热点名称固定为 `vpswifi`
- 默认开放热点，无密码，方便首次接入
- 后台不再展示蜂窝状态、运营商搜索、短信收件箱、转发记录这些和当前场景关系不大的内容
- 后台新增公网 IP 归属地、国家旗帜、CPU / 温度 / 内存等设备状态信息
- 后台支持显示 Xray / VLESS 远程连接二维码，方便直接扫码导入
- 安装时会主动关闭系统 `dnsmasq.service`，避免热点可见但客户端拿不到地址
- 兼容 `python3` 和 `python3.9`

## 功能

- **Captive Portal 配网**：手机连接热点后自动弹出门户，也可手动访问 `http://10.42.1.1`
- **失败自动回退**：保存了错误 WiFi 密码或上游信号异常时，会重新回到 `vpswifi`
- **后台管理**：联网后自动切换到后台页面，可在线查看状态和切换 WiFi
- **Bark 推送**：支持保存 Bark 地址并发送测试通知
- **远程访问展示**：如果设备上已经配置 Xray，会自动生成远程二维码
- **设备状态面板**：显示公网 IP、归属地、运营商、CPU 频率、温度、内存和负载

## 适用环境

- 高通 410 / MSM8916 / OpenStick 类设备
- 已刷入 ARM Debian 或 ARM Ubuntu
- 使用 `NetworkManager` 管理无线连接
- 存在可用无线网卡 `wlan0`

可选能力：

- Bark，用于联网成功后的通知或手动测试推送
- Xray，用于远程接入
- Cloudflare Tunnel 或 DDNS，用于异地访问

## SSH 连接设备

不同固件的 USB 管理网口地址可能不同，常见有：

```bash
ssh root@192.168.68.1
# 或
ssh root@10.42.0.1
# 或
ssh root@192.168.100.1
```

## 安装

### 方式一：本地上传后安装（推荐）

```bash
git clone https://github.com/bailylu/vpswifi-gateway.git
cd vpswifi-gateway
scp -r . root@192.168.68.1:/tmp/vpswifi-gateway/
ssh root@192.168.68.1
cd /tmp/vpswifi-gateway

# 首次安装，走热点配网
bash install.sh

# 预填 Bark 和上游 WiFi
bash install.sh https://api.day.app 你的BarkKey 你的WiFi名称 你的WiFi密码
```

### 方式二：设备已联网时直接克隆安装

```bash
ssh root@192.168.68.1
apt-get update
apt-get install -y git
git clone https://github.com/bailylu/vpswifi-gateway.git
cd vpswifi-gateway
bash install.sh
```

安装完成后执行：

```bash
reboot
```

## 安装参数说明

| 参数 | 说明 | 示例 |
| --- | --- | --- |
| `$1` | Bark 服务地址 | `https://api.day.app` |
| `$2` | Bark Key | `AbCdEfGhIjKlMn` |
| `$3` | 上游 WiFi 名称 | `MyHomeWiFi` |
| `$4` | 上游 WiFi 密码 | `password123` |

如果不传 `WiFi` 参数，设备重启后会直接进入 `vpswifi` 热点配网模式。

## 使用流程

### 首次配网

```text
设备开机
  -> 尝试连接已保存 WiFi（约 40 秒）
  -> 成功：进入后台管理模式
  -> 失败：开启热点 vpswifi（无密码）
  -> 手机连接热点
  -> 自动弹出门户 / 手动访问 http://10.42.1.1
  -> 填写上游 WiFi 和 Bark
  -> 设备自动重启
  -> 连上上游 WiFi
  -> 后台管理生效
```

### 错误密码回退

```text
保存了错误 WiFi 密码
  -> 开机尝试连接失败
  -> watchdog 写入失败原因
  -> 自动重新切回 vpswifi
  -> 手机重新进入门户修正配置
```

### 重启恢复

当已经保存了正确的上游 WiFi 后，设备重启会优先连接该网络；只有连接失败时才会回到 `vpswifi`。

## 后台页面会显示什么

- 当前连接的 WiFi 和设备局域网 IP
- 公网 IP、国家/地区、所在地、运营商
- CPU 核心数、当前频率、最高频率、CPU 温度
- 内存使用情况和系统负载
- WiFi 列表与切换入口
- Bark 配置与测试按钮
- Xray / VLESS 远程连接参数和二维码

后台默认运行在设备当前的局域网地址上，例如：

```text
http://192.168.3.20/
```

## 远程访问说明

这个仓库本身不负责安装 Xray 或 Cloudflare Tunnel，但如果设备上已经存在兼容配置，后台会自动读取并展示远程接入信息。

当前支持识别并展示两类方案：

- `Cloudflare Tunnel + VLESS / WS / TLS`
- `DDNS / 公网 IP + VLESS / Reality`

如果你把设备放在中国家里，那么你在美国连入后，流量会从中国这台设备所在网络出口出去。  
如果你把设备放在美国，那么你在中国连入后，流量会从美国这台设备所在网络出口出去。

后台会根据当前模式展示：

- 当前出口国家/地区
- Cloudflare 接入域名或远程入口域名
- 远程连接二维码
- WebSocket 路径或 Reality 参数

兼容读取的配置文件包括：

```text
/usr/local/etc/xray/config.json
/etc/vpswifi.conf
```

## 已验证流程

下面这些流程已经做过实机验证：

| 场景 | 结果 |
| --- | --- |
| 正确密码首次配网 | 通过 |
| 错误密码后自动回退热点 | 通过 |
| 回退后重新填写正确密码恢复联网 | 通过 |
| 重启后自动连回已保存 WiFi | 通过 |
| 手机手动打开 `http://10.42.1.1` | 通过 |
| 后台与门户按模式自动切换 | 通过 |

## 文件结构

```text
install.sh
sms_forwarder.sh
opt/
  admin/
    admin.py
  captive-portal/
    bark-notify.sh
    cp-setup.sh
    cp-teardown.sh
    modem-watchdog.sh
    portal.py
    provision-watchdog.sh
etc/
  NetworkManager/
    dispatcher.d/99-portal
    dnsmasq-shared.d/captive.conf
  systemd/system/
    admin-panel.service
    bark-notify.service
    captive-portal.service
    modem-watchdog.service
    provision-watchdog.service
    sms-forward.service
```

其中：

- `portal.py` 负责热点模式下的门户页面
- `admin.py` 负责联网后的后台管理页面
- `provision-watchdog.sh` 负责开机 40 秒后的联网检查与回退
- `99-portal` 负责在 AP / STA 两种模式之间切换服务

## 常见问题

**Q：手机连上热点后没有自动弹出门户？**  
A：直接手动打开 `http://10.42.1.1/` 即可。

**Q：填了错误密码以后怎么办？**  
A：设备会自动重新回到 `vpswifi`，再次连接热点重新配网就行。

**Q：热点能看到，但手机提示无法获取地址？**  
A：本项目安装时会主动停用系统 `dnsmasq.service`。如果你手动改过系统服务，确认它没有再次被启用。

**Q：USB 管理网口偶尔变成 `169.254.x.x` 是坏了吗？**  
A：这通常是 USB RNDIS 重新枚举后的表现，重新插拔设备或刷新网卡即可，不影响设备自身的热点回退逻辑。

**Q：如何重置为重新配网状态？**  

```bash
nmcli c delete <当前上游WiFi名称>
rm -f /var/lib/captive-portal/last_failed
reboot
```

## 技术说明

- **热点回退逻辑**：`provision-watchdog.sh` 开机等待 40 秒，如果 `wlan0` 仍未拿到有效上游地址，就写入失败原因并激活 `vpswifi`
- **门户弹窗原理**：AP 模式下，`dnsmasq-shared.d/captive.conf` 将 DNS 请求劫持到 `10.42.1.1`，`portal.py` 再对探测请求返回 302，引导手机弹出门户
- **服务互斥**：`captive-portal.service` 和 `admin-panel.service` 都占用 80 端口，通过 `NetworkManager` dispatcher 互斥启停
- **避免 DHCP 冲突**：安装脚本会停用系统 `dnsmasq.service`，避免它抢占热点共享所需端口
- **热点不会常驻**：`vpswifi` profile 被设置为 `autoconnect=no`，只有上游失败时才会手动启用，避免设备长期卡在 AP 模式

## License

MIT
