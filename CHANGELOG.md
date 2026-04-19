# Changelog

All notable changes to this project will be documented in this file.

## [2026-04-19] - Initial standalone release

This repository was split out as a standalone project from a customized deployment based on an earlier captive-portal/admin-panel setup for Qualcomm 410 / OpenStick devices.

### Added

- Added a standalone repository layout for `vpswifi-gateway`
- Added a dedicated `README.md` describing installation, recovery flow, and remote-access integration
- Added repository hygiene files:
  - `.gitignore`
  - `.gitattributes`
  - `LICENSE`
- Added `vpswifi` fallback hotspot branding across the standalone project
- Added admin-panel support for displaying:
  - public IP and geolocation
  - country flag / country name
  - CPU, memory, load, and temperature
  - Xray / VLESS remote connection information
  - Cloudflare Tunnel based remote QR code

### Changed

- Changed hotspot SSID from earlier project naming to `vpswifi`
- Changed portal and admin UI branding to `vpswifi`
- Changed the Xray / VLESS panel wording to match real usage:
  - remote clients exit through the network where the device is currently located
  - Cloudflare Tunnel mode and direct-entry mode are presented separately
- Changed the admin UI to focus on WiFi gateway use cases instead of modem-centric views
- Changed service startup scripts to resolve `python3` or `python3.9` automatically
- Changed Bark notification wording to match the new `vpswifi` naming

### Removed

- Removed modem-status-centric UI items from the main admin experience:
  - cellular signal / operator display
  - signal search actions
  - SMS inbox display
  - forwarding log display

### Fixed

- Fixed hotspot DHCP conflicts caused by system `dnsmasq.service` occupying the DHCP socket
- Fixed fallback hotspot flow so the device can reliably:
  - fail to connect to upstream WiFi
  - return to hotspot mode
  - reopen the captive portal
- Fixed the NetworkManager dispatcher script used for AP/STA mode switching
- Fixed mixed line-ending issues that could break shell scripts on device
- Fixed service launch behavior on devices that only provide `python3.9`
- Fixed admin UI behavior for Cloudflare Tunnel + VLESS / WS / TLS mode
- Fixed cases where Cloudflare mode still showed Reality-only fields such as `Short ID` and `Public Key`

### Validated

The following flows were manually tested on a live device:

- correct-password onboarding flow
- wrong-password fallback back to hotspot
- second onboarding attempt after fallback
- reboot after successful provisioning
- automatic reconnect to saved WiFi
- captive portal redirect to `http://10.42.1.1/`
- hotspot activation with SSID `vpswifi`

### Notes

- The hotspot is intentionally left open by default
- The fallback hotspot profile remains `autoconnect=no`
- The saved upstream WiFi profile remains `autoconnect=yes`
- In Cloudflare Tunnel mode, the remote QR code is generated for VLESS over WebSocket/TLS
