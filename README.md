# vpswifi-gateway

面向高通 410 / OpenStick 类随身 WiFi 设备的独立配网与管理项目。

这个仓库是从实际部署版本里拆出来的“可单独发布”版本，重点解决了下面这几件事：

- 首次开机连不上上游 WiFi 时，自动回退到开放热点 `vpswifi`
- 手机连接热点后，自动弹出门户；也可手动打开 `http://10.42.1.1`
- 输入正确 WiFi 后，设备重启并自动连回上游网络
- 输入错误 WiFi 后，设备会再次回退到 `vpswifi`
- 后续重启可稳定自动连回已保存的 WiFi
- 后台页面支持 WiFi 管理、Bark、设备状态、IP 归属地、Xray/VLESS 远程访问信息

## 适用场景

- 设备是高通 410 / OpenStick 类 Linux 随身 WiFi
- 系统是 Debian / Ubuntu ARM
- 你想要一个稳定的“热点配网 + 后台管理”底座
- 你可选搭配 Xray / Cloudflare Tunnel，把这台设备作为远程出口节点使用

## 当前版本特点

- 热点名称固定为 `vpswifi`
- 热点默认无密码
- Python 兼容 `python3` 和 `python3.9`
- 安装时会关闭系统 `dnsmasq.service`，避免和热点 DHCP 冲突
- 后台在 `Cloudflare Tunnel + VLESS / WS / TLS` 模式下会显示远程二维码
- 后台已去掉蜂窝状态、短信收件箱、转发记录等不必要展示

## 已实测通过

- 正确密码配网：通过
- 错误密码回退热点：通过
- 回退后再次输入正确密码恢复联网：通过
- 重启后自动连回已保存 WiFi：通过
- 热点门户自动接管：通过
- 手动访问 `http://10.42.1.1`：通过

## 安装

### 方式一：本地上传后安装

```bash
git clone https://github.com/<your-name>/vpswifi-gateway.git
cd vpswifi-gateway
scp -r . root@<device-ip>:/tmp/vpswifi-gateway/
ssh root@<device-ip>
cd /tmp/vpswifi-gateway
bash install.sh
```

### 方式二：预填上游 WiFi

```bash
bash install.sh https://api.day.app 你的BarkKey 你的WiFi名称 你的WiFi密码
```

### 参数说明

| 参数 | 说明 |
| --- | --- |
| `$1` | Bark 服务地址 |
| `$2` | Bark Key |
| `$3` | 上游 WiFi 名称 |
| `$4` | 上游 WiFi 密码 |

安装完成后执行：

```bash
reboot
```

## 使用流程

### 首次配网

```text
设备开机
  -> 尝试连接已保存 WiFi（约 40 秒）
  -> 失败后自动开启热点 vpswifi
  -> 手机连接热点
  -> 自动弹出门户 / 手动打开 http://10.42.1.1
  -> 填写 WiFi 和 Bark
  -> 设备重启
  -> 自动连接上游 WiFi
  -> 进入后台管理页面
```

### 日常使用

- 设备联网后，在局域网中打开后台页面
- 后台可查看：
  - 设备 IP、出口国家/地区、设备资源占用
  - 当前 WiFi
  - 远程访问二维码和连接参数
- 后台可操作：
  - 切换 WiFi
  - 配置 Bark
  - 重启 Xray

## 远程访问说明

这个仓库本身不负责安装 Xray，但如果设备上已经存在兼容配置：

- `/usr/local/etc/xray/config.json`
- `/etc/vpswifi.conf`

后台会自动显示：

- 远程接入方案
- Cloudflare 接入域名
- VLESS 远程连接二维码
- 当前出口国家 / 地区

如果你搭配的是 `Cloudflare Tunnel + VLESS / WS / TLS`，后台会按该模式生成二维码。

## 项目结构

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

## 常见问题

### 手机没有自动弹出门户

手动打开：

```text
http://10.42.1.1
```

### 输入错密码后怎么办

设备会在连接失败后重新回到 `vpswifi` 热点，重新配网即可。

### 电脑上的 USB 管理网口偶尔变成 `169.254.x.x`

这是 USB RNDIS 重新枚举后的常见现象，重新插拔设备或刷新网卡地址即可，不影响设备回退热点本身。

### 如何重置为重新配网状态

```bash
nmcli c delete <当前上游WiFi名称>
rm -f /var/lib/captive-portal/last_failed
reboot
```

## 发布建议

如果你准备把它作为一个新仓库发布，推荐仓库名直接使用：

```text
vpswifi-gateway
```

推荐简介可以写成：

```text
OpenStick / Qualcomm 410 captive portal and admin panel with vpswifi fallback hotspot.
```
